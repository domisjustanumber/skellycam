"""T-CAP-353 to T-CAP-366 (specs/windows-capture.md 4.5), T-UNX-240 and T-UNX-241 (specs/unix-capture.md): a log line does
not hold up a thread of a camera process, and the process ends in time with its last lines.

The tests through the app run PROCESS workers in real time. Their factory changes the console handler of skellylogs in the
camera process: `SLOW` takes 100 ms for each line, and `STUCK` does not return. The file handler comes before the console
handler, so a line that is in the file can still wait at the console. The tests with a child program use a real full pipe.
"""

import contextlib
import logging
import multiprocessing
import os
import queue
import re
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from skellycam.core.take_recorder.sidecar import MISSING
from skellycam.tests.capture.capture_session import (
    CaptureApp, block_payloads, product, ready_app_steps, take_files, take_rows, take_warnings,
    wait_exit)
from skellycam.tests.capture.fake_source import FakeScript, FakeSourceFactory
from skellycam.tests.capture.test_v4l2_shared_loop import V4L2AppFactory, keep_the_reservation, v4l2_app

LOG_THREAD = "skellycam.core.ipc.process_management.log_thread"
WARM_UP = 20  # `warm_up_frames` of the tests that start cameras in real time [ADR-J0T5]
HANG_S = 1.5  # as test_hangs.py
FAST, SLOW, STUCK = 0, 1, 2
SLOW_LINE_S = 0.1
WAIT_S = 30.0  # a wait for something that comes at once, on a slow test machine
DROPPED = re.compile(r"Camera (\w+): \d+ frames dropped up to row \d+ of the recording; \d+ in this recording")


# ----- the console of a camera process -----

def hold_console(speed):
    """In a camera process: the console handler obeys `speed`, inside its lock, as a real slow write does."""
    from skellylogs.handlers.colored_console import ColoredConsoleHandler

    if multiprocessing.parent_process() is None or hasattr(ColoredConsoleHandler, "product_emit"):
        return
    ColoredConsoleHandler.product_emit = emit = ColoredConsoleHandler.emit

    def held(handler, record):
        while speed.value == STUCK:
            time.sleep(0.005)
        if speed.value == SLOW:
            time.sleep(SLOW_LINE_S)
        emit(handler, record)

    ColoredConsoleHandler.emit = held


class ConsoleFactory(FakeSourceFactory):
    """Fake cameras whose processes have the console of `speed`. `no_source`: the source cannot be created."""
    no_source = False

    def __init__(self, scripts, **options):
        super().__init__(scripts, **options)
        self.speed = multiprocessing.Value("i", FAST, lock=False)  # no lock: a process that is killed cannot keep it

    def __call__(self, config):
        hold_console(self.speed)
        if self.no_source:
            raise RuntimeError("test: no source")
        return super().__call__(config)


class ConsoleV4L2Factory(V4L2AppFactory):
    def __init__(self, **options):
        super().__init__(**options)
        self.speed = multiprocessing.Value("i", FAST, lock=False)

    def __call__(self, config):
        hold_console(self.speed)
        return super().__call__(config)


@pytest.fixture
def forced(monkeypatch):
    """The names of the camera processes that the main process ended by force."""
    from skellycam.core.ipc.process_management.managed_worker import ManagedProcess

    names, terminate, kill = [], ManagedProcess.terminate, ManagedProcess.kill
    monkeypatch.setattr(ManagedProcess, "terminate", lambda worker: (names.append(worker.name), terminate(worker))[1])
    monkeypatch.setattr(ManagedProcess, "kill", lambda worker: (names.append(worker.name), kill(worker))[1])
    return names


@pytest.fixture
def log_dir(monkeypatch, tmp_path):
    """The log files of the camera processes of this test."""
    folder = tmp_path / "skellylogs"
    monkeypatch.setenv("SKELLYLOGS_LOG_DIR", str(folder))
    return folder


def file_text(log_dir):
    return "\n".join(path.read_text(encoding="utf-8") for path in sorted((log_dir / "logs").glob("*.log")))


@contextlib.contextmanager
def console_app(monkeypatch, scripts, **options):
    app = CaptureApp(monkeypatch, ConsoleFactory(list(scripts), **options), workers="process")
    try:
        yield app
    finally:
        app.factory.speed.value = FAST  # a process of the old code can still wait there
        app.close()


def close_group(app):
    response = app.client.delete("/skellycam/camera/group/close/all")
    assert response.status_code == 200, response.text


def app_lines():
    """The log lines that the camera processes sent to the log queue of the app since the last call."""
    lines_queue = product("skellylogs.handlers.websocket_log_queue_handler").WEBSOCKET_LOG_QUEUE
    lines = []
    with contextlib.suppress(queue.Empty):
        while True:
            lines.append(lines_queue.get_nowait())
    return lines


# ----- through the app -----

@pytest.mark.capture_timing
def test_t_cap_353_a_stuck_console_does_not_stop_the_camera_loop(monkeypatch, tmp_path, log_dir):
    # The start-up check of the second camera ends long before its rate goes up. On the real clock, the times of
    # `rate_windows` are those of `perf_counter`.
    faster_from = time.perf_counter() + 12.0
    scripts = [FakeScript(), FakeScript(rate_windows=((faster_from, faster_from + 1000.0, 60.0),))]
    with console_app(monkeypatch, scripts) as app:
        ready_app_steps(app)
        statuses = app.group.cameras.orchestrator.camera_statuses
        plain, fast = app.factory.camera_ids
        assert app.record_start(tmp_path).status_code == 200

        def line_of_the_drops(from_s=0.0, to_s=float("inf")):
            return any((match := DROPPED.fullmatch(line["message"])) and match.group(1) == fast
                       and from_s < line["created"] < to_s for line in app_lines())

        app.wait(line_of_the_drops, "a line of 10.8 with a good console")
        app.factory.speed.value = STUCK
        stuck_from = time.time()
        start = {camera_id: statuses[camera_id].frame_count.value for camera_id in (plain, fast)}
        replaced = statuses[plain].replaced_count.value
        # the state in the wait: without the log thread, the watch ends the camera whose loop waits, and the other runs on
        app.wait(lambda: all(app.state(camera_id) != "recording" or statuses[camera_id].frame_count.value >= first + 120
                             for camera_id, first in start.items()), "120 more images of each camera")
        assert [app.state(camera_id) for camera_id in (plain, fast)] == ["recording", "recording"]
        assert statuses[plain].replaced_count.value - replaced <= 10
        stuck_to = time.time()
        app.factory.speed.value = FAST
        app.wait(lambda: line_of_the_drops(stuck_from, stuck_to), "the line of 10.8 that the loop wrote in that time")
        assert app.record_stop().status_code == 200
        close_group(app)
    # one line a second: the lines of the stuck time are in the file too
    assert len(DROPPED.findall(file_text(log_dir))) >= 5


@pytest.mark.capture_timing
@pytest.mark.parametrize("case", ["fast", "slow", "slow and no source"])
def test_t_cap_357_each_line_of_a_normal_close(monkeypatch, log_dir, forced, case):
    with console_app(monkeypatch, [FakeScript()], warm_up_frames=WARM_UP) as app:
        camera_id = app.factory.camera_ids[0]
        if case == "slow and no source":
            app.factory.no_source, app.factory.speed.value = True, SLOW
            app.detect()
            app.apply([app.config(camera_id)])
            worker = app.worker(camera_id)
            wait_exit(worker)
            last = ["loop error: test: no source", "loop ended", "process completed", "exiting"]
        else:
            ready_app_steps(app)
            worker = app.worker(camera_id)
            app.factory.speed.value = SLOW if case == "slow" else FAST
            close_group(app)
            assert app.manager.closed_failures == {}
            last = ["frame in the gate", "loop ended", "process completed", "exiting"]
        assert worker.worker.exitcode == 0 and forced == []
    text = file_text(log_dir)
    places = [text.rfind(part) for part in last]
    assert -1 not in places and places == sorted(places), (dict(zip(last, places)), text[-3000:])


@pytest.mark.capture_timing
def test_t_cap_358_the_line_of_a_hang(monkeypatch, log_dir):
    """The control thread and the loop thread both end the process (6.6). The end of the first must not cut the wait of the
    other."""
    script = FakeScript(hang_at="set_controls", hang_s=HANG_S)
    with console_app(monkeypatch, [script], warm_up_frames=WARM_UP) as app:
        ready_app_steps(app)
        camera_id = app.factory.camera_ids[0]
        worker = app.worker(camera_id)
        app.factory.speed.value = SLOW
        app.factory.logs[camera_id].arm_hang()
        wait_exit(worker)
        assert worker.worker.exitcode == 1
    assert f"set_controls did not return in {HANG_S:g} s" in file_text(log_dir)


@pytest.mark.capture_timing
@pytest.mark.parametrize("end", ["close", "group flag"])
def test_t_cap_359_a_stuck_console_at_the_end_of_a_take(monkeypatch, tmp_path, log_dir, forced, end):
    """`group flag`: the camera processes end the take themselves, and then send its result just before their end. The watch
    of the group marks them `dead` there, also with exit code 0: no close of the group runs yet."""
    group_take = product("skellycam.core.camera_group.group_take").GroupTake
    collected, collect = [], group_take._collect_results

    def spy(self):
        collected.append(collect(self))
        return collected[-1]

    monkeypatch.setattr(group_take, "_collect_results", spy)
    with console_app(monkeypatch, [FakeScript(), FakeScript()], warm_up_frames=WARM_UP) as app:
        ready_app_steps(app)
        camera_ids = app.factory.camera_ids
        workers = [app.worker(camera_id) for camera_id in camera_ids]
        statuses = app.group.cameras.orchestrator.camera_statuses
        assert app.record_start(tmp_path).status_code == 200
        first = {camera_id: statuses[camera_id].frame_count.value for camera_id in camera_ids}
        app.wait(lambda: all(statuses[c].frame_count.value >= first[c] + 60 for c in camera_ids), "60 images of the take")
        app.factory.speed.value = STUCK
        if end == "group flag":
            app.group.ipc.should_continue = False
            for worker in workers:
                wait_exit(worker)
        close_group(app)
        assert [worker.worker.exitcode for worker in workers] == [0, 0] and forced == []
        if end == "close":
            assert app.manager.closed_failures == {}
    assert len(collected) == 1 and set(collected[0][0]) == set(camera_ids), collected  # the results that arrived
    if end == "close":
        assert take_warnings(tmp_path, "camera_dead") == []
    for camera_id in camera_ids:
        rows = take_rows(tmp_path, camera_id)
        sidecar = take_files(tmp_path)[camera_id][1].read_text(encoding="utf-8")
        assert sidecar.splitlines()[-1].startswith(f"# end rows={len(rows)} "), sidecar[-300:]
        assert len(rows) >= 50 and len(block_payloads(tmp_path, camera_id)) == len(rows)


@pytest.mark.capture_timing
def test_t_cap_364_a_hang_in_a_take_with_a_slow_console(monkeypatch, tmp_path, log_dir):
    scripts = [FakeScript(hang_at="set_controls", hang_s=HANG_S), FakeScript()]
    with console_app(monkeypatch, scripts, warm_up_frames=WARM_UP) as app:
        ready_app_steps(app)
        hung, other = app.factory.camera_ids
        worker, status = app.worker(hung), app.group.cameras.orchestrator.camera_statuses[other]
        assert app.record_start(tmp_path).status_code == 200
        time.sleep(1.0)
        app.factory.speed.value = SLOW
        app.factory.logs[hung].arm_hang()
        wait_exit(worker)
        assert worker.worker.exitcode == 1
        after = status.frame_count.value + 30
        app.wait(lambda: status.frame_count.value >= after, "the other camera records on")
        assert app.record_stop().status_code == 200
        close_group(app)
    # as T-REC-44: the rows go to the stop, and the MKV stays short
    rows, blocks = take_rows(tmp_path, hung), len(block_payloads(tmp_path, hung))
    assert 0 < blocks < len(rows) == len(take_rows(tmp_path, other))
    assert all(row.flags & MISSING and row.byte_offset is None for row in rows[blocks:])
    assert len(take_warnings(tmp_path, "camera_file_short")) == 1
    assert take_files(tmp_path)[hung][1].read_text(encoding="utf-8").splitlines()[-1].startswith("# end rows=")


@pytest.mark.capture_timing
@pytest.mark.skipif(sys.platform == "win32", reason="Windows has no SIGTERM handler: `terminate` ends the process at once")
def test_t_unx_240_sigterm_with_a_stuck_console(monkeypatch, log_dir):
    with console_app(monkeypatch, [FakeScript()], warm_up_frames=WARM_UP) as app:
        ready_app_steps(app)
        camera_id = app.factory.camera_ids[0]
        worker = app.worker(camera_id)
        app.factory.speed.value = STUCK
        os.kill(worker.worker.pid, signal.SIGTERM)
        wait_exit(worker, timeout=WAIT_S)
        assert worker.worker.exitcode == 0
        assert app.factory.logs[camera_id].closes.value == 1


@pytest.mark.capture_timing
def test_t_unx_241_the_tries_of_the_close_with_a_stuck_console(monkeypatch, log_dir, forced):
    factory = ConsoleV4L2Factory(prepare=keep_the_reservation)
    with v4l2_app(monkeypatch, factory, workers="process") as app:
        try:
            ready_app_steps(app)
            camera_id = factory.camera_ids[0]
            worker = app.worker(camera_id).worker
            factory.speed.value = STUCK
            start = time.monotonic()
            close_group(app)
            facts = dict(close_s=round(time.monotonic() - start, 2), forced=forced, exitcode=worker.exitcode,
                         memory=app.manager.closed_failures)
            print(facts)
            assert forced == [] and worker.exitcode == 0 and app.manager.closed_failures == {}, facts
            assert app.manager.diagnostics()[camera_id]["usb_alt_left"] == 11
        finally:
            factory.speed.value = FAST


# ----- a child program with a full pipe -----

CHILD = """
import logging
import multiprocessing
import os
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

from skellycam.core.ipc.process_management.managed_worker import _process_entry_point

case, folder = sys.argv[1], Path(sys.argv[2])


def fill_the_console():
    os.set_blocking(1, False)
    for size in (4096, 1):
        try:
            while os.write(1, b"x" * size):
                pass
        except OSError:
            pass
    os.set_blocking(1, True)


def a_take_writer_that_ends_later():
    from skellycam.core.take_recorder import CameraTakeWriter

    writer = object.__new__(CameraTakeWriter)
    writer.spec, writer._k = SimpleNamespace(camera_id="0"), 0
    writer._mkv, writer._csv = open(folder / "camera.mkv", "wb"), open(folder / "camera.csv", "wb")

    def end():
        (folder / "started").touch()
        time.sleep(float(sys.argv[3]))
        writer._fail(OSError("test: a write error"))
        (folder / "files").write_text(f"{writer._mkv.closed} {writer._csv.closed}")

    threading.Thread(target=end, name="take-writer-0").start()


def target():
    logging.getLogger("skellycam.tests").warning("a line of the target")
    if case == "writer":
        a_take_writer_that_ends_later()
    elif case == "ValueError":
        raise ValueError("made by the test")
    elif case == "SystemExit":
        raise SystemExit(3)


if __name__ == "__main__":
    if sys.argv[4] == "stuck":
        fill_the_console()
    _process_entry_point(target_fn=target, name="log-thread", shutdown_flag=multiprocessing.Value("b", False),
                         log_queue=multiprocessing.Queue(), worker_kwargs={}, own_log_thread=True)
"""


@contextlib.contextmanager
def child(folder, case, console, after_s=0.0):
    """The child program. Nobody reads its standard output; its standard error goes to a file."""
    env = {**os.environ, "SKELLYLOGS_LOG_DIR": str(folder / "skellylogs")}
    with open(folder / "stderr.txt", "wb") as errors:
        process = subprocess.Popen([sys.executable, "-c", CHILD, case, str(folder), str(after_s), console],
                                   stdout=subprocess.PIPE, stderr=errors, env=env)
        try:
            yield process
        finally:
            process.kill()
            process.wait()
            process.stdout.close()


def end_of(process, folder):
    try:
        return process.wait(timeout=60.0)
    except subprocess.TimeoutExpired:
        pytest.fail(f"the process did not end: {(folder / 'stderr.txt').read_text(errors='replace')[-2000:]}")


def test_t_cap_360_a_take_writer_that_ends_after_the_loop(tmp_path):
    with child(tmp_path, "writer", "stuck", after_s=1.0) as process:
        assert end_of(process, tmp_path) == 0, (tmp_path / "stderr.txt").read_text(errors="replace")
    assert (tmp_path / "files").read_text() == "True True"


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has no SIGTERM handler: `terminate` ends the process at once")
def test_t_unx_240_sigterm_in_the_wait_for_a_take_writer(tmp_path):
    with child(tmp_path, "writer", "stuck", after_s=2.0) as process:
        deadline = time.monotonic() + 60.0
        while not (tmp_path / "started").exists():
            assert time.monotonic() < deadline and process.poll() is None, "the thread of the writer did not start"
            time.sleep(0.01)
        time.sleep(0.5)  # the main thread of the child waits for the writer now
        process.send_signal(signal.SIGTERM)
        assert end_of(process, tmp_path) == 0
    assert (tmp_path / "files").read_text() == "True True"


@pytest.mark.parametrize("console", ["good", "stuck"])
@pytest.mark.parametrize("case, code", [("ValueError", 1), ("SystemExit", 3)])
def test_t_cap_363_the_exit_code_after_an_error(tmp_path, case, code, console):
    with child(tmp_path, case, console) as process:
        assert end_of(process, tmp_path) == code, (tmp_path / "stderr.txt").read_text(errors="replace")
    parts = ["started"]  # the first line: the file has it before a stuck console holds it
    if console == "good":
        parts += ["Traceback", "ValueError: made by the test"] if case == "ValueError" else ["exiting uncleanly"]
    text = file_text(tmp_path / "skellylogs")
    assert [part for part in parts if part not in text] == [], text[-3000:]


RESULT = b"a take result" * 100_000  # over the size of a pipe on each system


def end_with_a_result_that_nobody_reads(speed, results, returned):
    hold_console(speed)
    logging.getLogger("skellycam.tests").warning("a line that waits at the console")
    results.put(RESULT)
    results.close()  # as `_flush_diagnostics`: the feeder thread writes what waits
    returned.set()


def test_t_cap_365_a_result_that_is_not_in_its_pipe_at_the_deadline(log_dir):
    """The main process reads the result late, after the 1.0 s of the end. The process must wait for that read."""
    from skellycam.core.ipc.process_management.managed_worker import ManagedProcess

    results, returned = multiprocessing.Queue(), multiprocessing.Event()
    speed = multiprocessing.Value("i", STUCK, lock=False)
    worker = ManagedProcess(
        target=end_with_a_result_that_nobody_reads, name="late-result", shutdown_flag=multiprocessing.Value("b", False),
        log_queue=multiprocessing.Queue(), kwargs=dict(speed=speed, results=results, returned=returned),
        own_log_thread=True)
    worker.start()
    try:
        assert returned.wait(60.0), "the target did not end"
        worker.join(3.0)  # the deadline of the log thread is 1.0 s after the end of the target
        assert worker.is_alive(), f"the process ended with exit code {worker.exitcode} and its result is lost"
        assert results.get(timeout=WAIT_S) == RESULT
        worker.join(WAIT_S)
        assert worker.exitcode == 0
    finally:
        if worker.is_alive():
            worker.kill()
        worker.join(WAIT_S)


# ----- the log thread alone -----

class Sink(logging.Handler):
    """Keeps each line with the thread that wrote it. `hold` makes each write wait for `release`."""

    def __init__(self, level=logging.NOTSET, hold=False):
        super().__init__(level)
        self.lines, self.writers = [], []
        self.holds, self.release = threading.Event(), threading.Event()
        if not hold:
            self.release.set()

    def emit(self, record):
        self.holds.set()
        self.release.wait(WAIT_S)  # a log call that writes on the main thread must fail the test, not stop the run
        self.writers.append(threading.current_thread())
        self.lines.append(self.format(record))


@pytest.fixture
def logs():
    """`logs(*handlers)` gives (a logger of its own, its log thread). The root logger does not change."""
    made = []

    def make(*handlers):
        logger = logging.Logger("skellycam.tests.log_thread", logging.DEBUG)
        thread = product(LOG_THREAD).LogThread(list(handlers))
        logger.addHandler(thread.handler)
        made.append((thread, handlers))
        return logger, thread

    yield make
    for thread, handlers in made:
        for handler in handlers:
            if isinstance(handler, Sink):
                handler.release.set()
        assert thread.finish(WAIT_S)


def in_thread(function, *arguments):
    thread = threading.Thread(target=function, args=arguments, daemon=True)
    thread.start()
    return thread


def returns(thread):
    thread.join(WAIT_S)
    return not thread.is_alive()


def test_t_cap_354_a_line_does_not_wait_for_a_handler(logs):
    sink = Sink(hold=True)
    logger, _ = logs(sink)
    assert returns(in_thread(logger.info, "first"))
    assert sink.holds.wait(WAIT_S)  # the handler holds its lock now
    assert returns(in_thread(logger.info, "second")) and sink.lines == []


def test_t_cap_354_a_line_does_not_wait_for_the_text_of_another_line(logs):
    in_text, go_on = threading.Event(), threading.Event()

    class SlowText(Exception):
        def __str__(self):
            in_text.set()
            go_on.wait()
            return "slow text"

    def log_an_exception():
        try:
            raise SlowText()
        except SlowText:
            logger.exception("an exception")

    sink = Sink()
    logger, thread = logs(sink)
    slow = in_thread(log_an_exception)
    try:
        assert in_text.wait(WAIT_S)
        assert returns(in_thread(logger.info, "the line of another thread"))
    finally:
        go_on.set()
    assert returns(slow) and thread.finish(WAIT_S)
    assert sink.lines[0] == "the line of another thread" and "slow text" in sink.lines[1]


def test_t_cap_355_the_lines_do_not_change(logs, tmp_path):
    from skellylogs.filters.delta_time import DeltaTimeFilter
    from skellylogs.formatters.custom_formatter import CustomFormatter
    from skellylogs.log_format_string import LOG_FORMAT_STRING

    class Records(Sink):
        def __init__(self, **options):
            super().__init__(**options)
            self.setFormatter(CustomFormatter(LOG_FORMAT_STRING))
            self.addFilter(DeltaTimeFilter())
            self.times = []

        def emit(self, record):
            self.times.append((record.created, record.delta_t))
            super().emit(record)

    direct, late, loud = Records(), Records(hold=True), Records(level=logging.ERROR)
    logger, thread = logs(late, loud)
    logger.addHandler(direct)
    logger.info("no argument, 100 % text")
    logger.warning("%s of %d", "argument", 3)
    time.sleep(0.05)
    assert returns(in_thread(logger.debug, "another thread"))
    try:
        raise ValueError("made by the test")
    except ValueError:
        logger.exception("an error with %s", "a traceback")
    assert late.lines == []
    late.release.set()
    assert thread.finish(WAIT_S)

    def no_delta(line):
        return re.sub(r"-?[\d.]+ms", "", line)
    assert [no_delta(line) for line in late.lines] == [no_delta(line) for line in direct.lines]
    assert len(late.lines) == 4 and "ValueError: made by the test" in late.lines[3]
    assert [created for created, _ in late.times] == [created for created, _ in direct.times]
    created = [created for created, _ in late.times]
    assert [delta for _, delta in late.times[1:]] == [
        f"{(b - a) * 1000:.3f}ms" for a, b in zip(created, created[1:])]
    assert len(loud.lines) == 1 and "an error with a traceback" in loud.lines[0]
    assert set(late.writers) == {thread.thread}


def test_t_cap_355_arguments_that_do_not_fit(logs, capfd):
    sink = Sink()
    logger, thread = logs(sink)
    logger.info("%d images", "three")
    assert thread.finish(WAIT_S)
    assert len(sink.lines) == 1 and "%d images" in sink.lines[0] and "TypeError" in sink.lines[0]
    assert capfd.readouterr().err == ""  # no write by the thread that logs


LEFT_OUT = "10 log lines left out: the log output was too slow"


def fill(logger, sink, level, count):
    """One line that the handler holds, then `count` lines that wait."""
    logger.log(level, "held")
    assert sink.holds.wait(WAIT_S)
    for number in range(count):
        logger.log(level, "line %d", number)


def test_t_cap_356_the_count_of_the_lines_left_out_at_the_end(logs):
    sink = Sink(hold=True)
    logger, thread = logs(sink)
    fill(logger, sink, logging.DEBUG, 1010)
    logger.error("the error")
    sink.release.set()
    assert thread.finish(WAIT_S)
    assert sink.lines == ["held", *(f"line {n}" for n in range(1000)), "the error", LEFT_OUT]


def test_t_cap_356_the_count_of_the_lines_left_out_before_the_next_line(logs):
    sink = Sink(hold=True)
    logger, thread = logs(sink)
    fill(logger, sink, logging.DEBUG, 1010)
    logger.error("the error")
    sink.release.set()
    deadline = time.monotonic() + WAIT_S
    while "the error" not in sink.lines:
        assert time.monotonic() < deadline
        time.sleep(0.005)
    logger.info("the next line")
    assert thread.finish(WAIT_S)
    assert sink.lines[-3:] == ["the error", LEFT_OUT, "the next line"]


def test_t_cap_356_warnings_have_more_room(logs):
    sink = Sink(hold=True)
    logger, thread = logs(sink)
    fill(logger, sink, logging.WARNING, 2010)
    sink.release.set()
    assert thread.finish(WAIT_S)
    assert sink.lines == ["held", *(f"line {n}" for n in range(2000)), LEFT_OUT]


def test_t_cap_358_two_threads_wait_for_the_same_end(logs):
    sink = Sink(hold=True)
    logger, thread = logs(sink)
    logger.error("the line of the hang")
    assert sink.holds.wait(WAIT_S)
    ended = []

    def finish(name):
        logger.warning(name)
        ended.append((thread.finish(WAIT_S), list(sink.lines)))

    first = in_thread(finish, "first")
    deadline = time.monotonic() + WAIT_S
    while thread.deadline is None:  # the first thread waits for the end
        assert time.monotonic() < deadline
        time.sleep(0.005)
    second = in_thread(finish, "second")
    second.join(0.2)
    assert second.is_alive() and ended == [], "the second thread did not wait"
    sink.release.set()
    assert returns(first) and returns(second)
    assert ended == [(True, ["the line of the hang", "first", "second"])] * 2


def test_t_cap_361_no_thread_waits_after_the_end(logs):
    sink = Sink(hold=True)
    logger, thread = logs(sink)
    logger.info("held")
    assert sink.holds.wait(WAIT_S)
    assert thread.finish(0.05) is False
    other = in_thread(logger.error, "a line after the end")
    assert returns(other)
    sink.release.set()
    assert returns(thread.thread)
    assert other not in sink.writers


def test_t_cap_362_an_error_of_a_handler_does_not_stop_the_log(logs, monkeypatch):
    class BadFilter(logging.Filter):
        def filter(self, record):
            raise RuntimeError("test: a filter")

    class BadHandler(Sink):
        def handle(self, record):
            raise RuntimeError("test: a handler")

    monkeypatch.setattr(logging, "raiseExceptions", False)  # no text of the closed console in the test output
    filtered = Sink()
    filtered.addFilter(BadFilter())
    read_fd, write_fd = os.pipe()
    os.close(read_fd)
    closed_console = open(write_fd, "w", encoding="utf-8")
    try:
        good = Sink()
        logger, thread = logs(filtered, BadHandler(), logging.StreamHandler(closed_console), good)
        logger.info("first")
        logger.info("second")
        assert thread.finish(WAIT_S)
        assert good.lines == ["first", "second"]
    finally:
        with contextlib.suppress(OSError):  # the close writes the text that the pipe refused
            closed_console.close()


@pytest.mark.parametrize("flush_s, wait_s", [(None, 1.0), (0.0, 1.0), (0.3, 0.7), (0.8, 0.2), (5.0, 0.2)])
def test_t_cap_366_the_messages_and_the_lines_share_one_deadline(monkeypatch, flush_s, wait_s):
    """`flush_s`: how long the messages took after `begin_end`; None: the loop had no source, so there was no flush."""
    log_thread = product(LOG_THREAD)
    now, waits = [100.0], []
    monkeypatch.setattr(log_thread, "time", SimpleNamespace(monotonic=lambda: now[0]))
    monkeypatch.setattr(log_thread, "threading", SimpleNamespace(enumerate=lambda: []))  # not the threads of pytest
    monkeypatch.setattr(log_thread, "_current", SimpleNamespace(finish=lambda limit_s: waits.append(limit_s) or True))
    monkeypatch.setattr(log_thread, "_end_by", None)
    if flush_s is not None:
        assert log_thread.begin_end() == pytest.approx(100.8)
        now[0] += flush_s
    log_thread.end_process(0)
    assert waits == [pytest.approx(wait_s)]
