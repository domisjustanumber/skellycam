# 5PZ6 — Choices of the design lane for the camera processes that the caller did not see, and one open question

**Status:** proposed, 2026-12-07 (agent of the design lane of Q1218; the user did not decide these choices).

## Decision

The rule of the user is rule 1 of
[ADR-8V1N](8V1N-decisions-of-the-user-certify-ends-unseen-camera-processes-q1218-q1219.md) (option (b)). This entry
holds the choices of the design in `specs/certify.md` 9.3, 9.5, 17 (T-CERT-218, T-CERT-219) and 19.2 item 6.

1. **Each stop, not only a crash.** The lookup runs in each stop of `_ChildSession`, after the main process of
   the session child has ended (a wait on its sentinel, at most `EXIT_LIMIT_S`). A cancel, an abandon, the end of
   the budget, a time-out, a `bad-output` and a hang at the exit also have a gap: `stop()` reads the tree, then
   kills. A camera process that starts between the read and the end of the main process is not in the tree.
2. **The same treatment.** A found process gets the wait and the kill of the stop that found it. The report gets
   no new field, and no rule of 8.3 changes.
3. **Windows identity.** Three rules together: the parent pid is the pid of the session child; the create time
   is not before the create time of the session child (read just after the start); the caller still holds the
   handle of the session child. No check of the command line: each child of the session child is a process of
   this run, as `remember()` already treats it.
4. **One snapshot.** The lookup uses `psutil._ppid_map()`, a private call of psutil. The pin `psutil==7.2.2` holds
   it, and T-CERT-219 fails when it goes. The public `process_iter(["ppid"])` takes about 5 s on a first scan on
   Windows (one snapshot for each process).
5. **The seam of the test.** T-CERT-218 replaces `_ChildSession.remember` with a no-op. Thus the lookup is not in
   `remember()`, and the test needs no new product seam and no sleep on a race.
6. **Linux and macOS until the answer.** The same code runs and finds nothing. T-CERT-218 is
   `xfail(strict=True)` there, so the CI jobs of Linux and macOS give the [NV] fact of item 7.
7. **Open question for the user** (no Q number yet). On Linux and macOS the system gives an orphan to pid 1 or to
   a subreaper when its parent ends [NV]. A lookup by the parent pid after the death then finds nothing. A more
   frequent `remember()` and a snapshot at the death leave a gap, so they are not correct. The options:
   - (A) The session child calls `os.setsid()` at its start, before it starts a camera process. Each camera
     process and its children inherit the process group. A stop waits with `os.killpg(pid, 0)` until it gives
     `ESRCH`, and kills with `os.killpg(pid, SIGKILL)`. POSIX does not reuse a process group id while a member of
     the group lives [NV]. Cost: Ctrl+C of a console then reaches only the caller; the caller then stops the
     session in its `finally` (the Ctrl+C bullet of 9.3 changes).
   - (B) The session child sets an environment token; the caller reads the environment of each process. No
     signal change, but a scan of each process, and the read on macOS is [NV].
   - (C) No change on Linux and macOS: the camera process ends at its heartbeat limit, about 10 s after the
     crash, and holds the camera until then.

   Recommendation: (A). It is exact, it needs nothing from the crashed child, and it is one call in the child
   and two calls in the caller. It is not option (b) as worded, so it needs the answer of the user.

## Reason

1. A crash is not the only stop with a gap (item 1). One lookup in `stop()` covers each path with one code path.
2. The rules of 8.3 already give `camera-not-restored` for a camera with a step that ran at a stop. The fault
   gave only the extra row `not-deleted`.
3. On Windows, the handle of the session child stops the reuse of its pid. Thus rules 1 and 2 of item 3 find
   only children of this session child, and a check of the command line adds nothing.
4. The lookup must be fast in a cancel: about 9 ms for one snapshot against about 5 s.

## Evidence

Local study, this Windows machine only, Python 3.13.18, psutil 7.2.2, about 560 processes
([`probe_orphan_after_parent_death.py`](../scripts/probe_orphan_after_parent_death.py)): a spawn child starts a
spawn grandchild and ends with `os._exit(7)`. Then `psutil.Process(<dead child pid>)` raises `NoSuchProcess`, so
`remember()` after the death finds nothing. `psutil._ppid_map()` (8.9 ms) gives the grandchild with the dead pid
as its parent; its create time is 0.064 s after the child; its command line holds `--multiprocessing-fork` and
`parent_pid=<dead pid>`. The kill ends it. The first `process_iter(["ppid"])` took 4909 ms. A grandchild whose
parent ends during its spawn start dies itself (`PermissionError` in `spawn_main`).

Code facts: `skellycam/core/certify/run.py`, `_drive` calls `remember()` only when more than 1.0 s passed;
`_ChildSession.stop` calls `remember()`, then `kill_tree` (kill) or `process.kill()` (grace), then waits only for
`self.tree`; the crash path calls `stop("grace")` in the `finally` of `_run`, after the child is dead. The test
helper `descendants()` of `test_certify_review.py` does not see an orphan, so T-CERT-218 keeps the processes
before the kill.

The Linux and macOS facts are not verified. T-CERT-218 in their CI jobs gives the result (no device needed).

## Alternatives rejected

- A retry of the folder delete: rule 3 of ADR-8V1N.
- A `remember()` more frequently, or a snapshot at the death: a camera process can start after the last read.
- A Windows job object: more code than the lookup, and the lookup works on Windows.
- A Linux subreaper (`PR_SET_CHILD_SUBREAPER`) in the caller: Linux only, and it changes the process of the
  caller (FreeMoCap) for each child that it has.

## Open work

[open-work.md](../open-work.md)
