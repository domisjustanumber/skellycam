"""The log thread of a camera process (specs/windows-capture.md 4.5): a log line never holds up the thread that writes it.

skellylogs puts its handlers (the log file, the log queue of the app, the console) on the root logger, and a handler writes
on the thread of the caller. A busy disk or a full pipe then stops the camera loop. `start` moves these handlers to one
thread of their own. Each other thread only puts its line in a queue in memory.
"""
import copy
import logging
import multiprocessing.util
import os
import queue
import threading
import time

from skellylogs.filters.delta_time import DeltaTimeFilter

LINES_LIMIT = 1000  # lines that wait: a DEBUG or INFO line is left out from here on
WARNING_LINES_LIMIT = 2000  # the same for WARNING and above
REPORT_BELOW = 500  # the count of the lines left out goes out when fewer lines wait
END_LIMIT_S = 1.0  # the end of a camera process: its messages and its log lines together
LAST_WAIT_S = 0.2  # the part of that time that the messages leave to the log lines

_exception_format = logging.Formatter()


class _CallTimeFilter(logging.Filter):
    """`delta_t` from the times of the calls. The filter of skellylogs reads the clock at the write."""

    def __init__(self) -> None:
        super().__init__()
        self.previous = time.time()

    def filter(self, record: logging.LogRecord) -> bool:
        record.delta_t = f"{max(0.0, record.created - self.previous) * 1000:.3f}ms"
        self.previous = record.created
        return True


def _complete(record: logging.LogRecord) -> logging.LogRecord:
    """A copy with its text and the text of its exception: the arguments can change before the write."""
    line = copy.copy(record)
    try:
        line.msg = record.getMessage()
    except Exception as error:  # as the handlers of `logging`: a bad log call raises nothing
        text = record.msg if isinstance(record.msg, str) else type(record.msg).__name__
        line.msg = f"{text} (the arguments do not fit: {type(error).__name__}: {error})"
    line.args = None
    if record.exc_info:
        line.exc_text = record.exc_text or _exception_format.formatException(record.exc_info)
        line.exc_info = None  # no frames of the caller stay alive in the queue
    return line


class _QueueEnd(logging.Handler):
    """The one handler of the loggers. It has no lock of its own: `handle` does not call `acquire`."""

    def __init__(self, log_thread: "LogThread") -> None:
        super().__init__()
        self.log_thread = log_thread

    def handle(self, record: logging.LogRecord) -> bool:
        self.log_thread.put(_complete(record))  # the text first: a slow `__str__` holds no lock
        return True


class LogThread:
    """Owns `handlers`. Put `handler` on a logger in their place."""

    def __init__(self, handlers: list[logging.Handler]) -> None:
        self.handlers = handlers
        for handler in handlers:
            handler.filters = [_CallTimeFilter() if isinstance(one, DeltaTimeFilter) else one for one in handler.filters]
        self.handler = _QueueEnd(self)
        self.deadline: float | None = None  # set by the first `finish`
        # A signal handler can log while its thread is in `put`: SimpleQueue and RLock allow that.
        self._lines = queue.SimpleQueue()
        self._lock = threading.RLock()  # held for the count and the put, never for a handler or a text
        self._left_out = 0
        self._closed = False
        self._written = threading.Event()
        self.thread = threading.Thread(target=self._run, name="log writer", daemon=True)
        self.thread.start()

    def put(self, line: logging.LogRecord) -> None:
        with self._lock:
            if self._closed:
                return
            waiting = self._lines.qsize()
            if waiting >= (WARNING_LINES_LIMIT if line.levelno >= logging.WARNING else LINES_LIMIT):
                self._left_out += 1
                return
            if self._left_out and waiting < REPORT_BELOW:
                self._lines.put(self._left_out_line())
            self._lines.put(line)

    def finish(self, limit_s: float) -> bool:
        """Wait until each line is written, at most `limit_s`. True when it is. A line that comes later goes nowhere.
        A second caller waits for the end of the first one."""
        with self._lock:
            if self.deadline is None:
                self.deadline = time.monotonic() + limit_s
                self._lines.put(None)
        if self._written.wait(max(0.0, self.deadline - time.monotonic())):
            return True
        with self._lock:
            self._closed = True
        return False

    def _left_out_line(self) -> logging.LogRecord:
        count, self._left_out = self._left_out, 0
        return logging.LogRecord(__name__, logging.WARNING, __file__, 0,
                                 f"{count} log lines left out: the log output was too slow", None, None, func="put")

    def _run(self) -> None:
        ending = False
        while not (ending and self._close_when_empty()):
            line = self._lines.get()
            if line is None:
                ending = True
            else:
                self._write(line)
        if self._left_out:
            self._write(self._left_out_line())
        self._written.set()

    def _close_when_empty(self) -> bool:
        with self._lock:
            if self._lines.empty():
                self._closed = True
                return True
            return False

    def _write(self, line: logging.LogRecord) -> None:
        for handler in self.handlers:
            if line.levelno < handler.level:
                continue
            try:
                handler.handle(line)
            except Exception:
                pass  # a filter or a console that fails must not stop the log file


_current: LogThread | None = None  # of this process
_end_by: float | None = None


def start() -> None:
    """Move the handlers of the root logger to the log thread of this process."""
    global _current
    root = logging.getLogger()
    log_thread = LogThread(root.handlers[:])
    for handler in log_thread.handlers:
        root.removeHandler(handler)
    root.addHandler(log_thread.handler)
    _current = log_thread


def begin_end() -> float:
    """The start of the end of a camera process: the `time.monotonic()` until which its messages may wait."""
    global _end_by
    _end_by = time.monotonic() + END_LIMIT_S
    return _end_by - LAST_WAIT_S


def finish_before_hard_end() -> None:
    """6.6: the last lines go out before `os._exit`. Nothing with no log thread."""
    if _current is not None:
        _current.finish(END_LIMIT_S)


def end_process(exit_code: int) -> None:
    """The last call of the main thread. Return when each line is written; the process then ends as usual. Else a handler
    still waits for its disk or its console, and the usual end would wait for it with no limit: end the process here."""
    if _current is None:
        return
    end_by = _end_by if _end_by is not None else time.monotonic() + END_LIMIT_S
    for thread in threading.enumerate():
        if not thread.daemon and thread is not threading.current_thread():
            thread.join()  # no limit, as Python does: it saves a take
    if _current.finish(max(LAST_WAIT_S, end_by - time.monotonic())):
        return
    # shortcut: a private name of multiprocessing. It is what the usual end runs (close the queues, wait for the messages
    # that are not in their pipes), with no flush of the console. The public way (`close` and `join_thread` of each queue) needs
    # the list of the queues, also after an end with no flush. Python is pinned to one version, and this code is pure Python.
    multiprocessing.util._exit_function()
    os._exit(exit_code)
