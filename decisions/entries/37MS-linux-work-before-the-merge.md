# 37MS — Decisions of the user on the Linux work before the merge

**Status:** accepted, 2026-12-23 (user; commit to dom/linux-plan-decisions). Rules 12 to 15 have no absorb document:
they are rules for the work of an agent. The specs state the other rules
([`specs/unix-capture.md`](../../specs/unix-capture.md#4151-the-linux-work-before-the-merge-37ms) 4.15.1, 4.13.1, 10.2
and 10.3, and [`specs/certify.md`](../../specs/certify.md#113-how-the-product-uses-it-u) 11.3).

## Decision

On 2026-12-23 the agent asked the user numbered questions about the plan of the native Linux camera work. Each question
had a recommended answer. The user accepted each one, but for the words below. (Qn) is the number in that session, not
a Q number of this log. This entry supersedes
[ADR-73SV](73SV-decisions-of-the-user-on-the-next-work-of-the-linux-v4l2-source.md).

1. **The merge (Q32).** The user: "keep everything on the v4l2 branch for now. I want this to be fully tested and
   end-to-end reviewed before merging". `dom/linux-v4l2-source` merges into `dom/native-jpeg-next` only after rules
   2, 4 and 5. The user then decides.
2. **The build (Q39, Q42).** Before the merge, the branch gets these parts, in this order: the reserved bandwidth in
   the "USB connections" pop-up, the start order of a group by USB reservation, the UI texts, the exclusive access,
   and the certify work with the switch that turns Linux capture on after a passed run.
3. **Certify comes last (Q42).** The user: "do the certify tests last, once we've figured out what works and what
   doesn't and what we want to actually certify." A UI text that needs a result of a certify run comes with the
   certify work. The user decides at that point what certify checks on Linux.
4. **"Fully tested" (Q40)** is the test list of the merge gate in 4.15.1. The generic camera is not in it: "the
   generic camera never hits 30 fps, it's a known issue. It's always ~25fps." It stays refused, as on Windows.
5. **The review (Q41)** has four separate read-only reviewers (4.15.1). A fix of a serious finding gets a new review.
   Then the user tries the app with real cameras. That is the last step before the question about the merge.
6. **Camera runs (Q35).** Runs at 30 fps can use any number of cameras. Runs at 60 fps or more use one camera at a
   time. The agent asks before a run of two or more cameras at 60 fps or more.
7. **The Razer Kiyo Pro (Q36)** gets its one open last, alone, at 1280x720 and 30 fps, when the user says that they
   are at the laptop.
8. **The hub test (Q34)** uses the OV9281 and two AR0234 cameras on the USB 2 hub, without the generic camera and the
   Kiyo Pro. If all three fit at 1280x720 and 30 fps, the agent asks before it tries 60 fps.
9. **The pauses under load (Q37).** A separate process measures now whether the pauses of the loop passes are real.
   The bound of 1 s in `test_stall_watch.py` stays.
10. **The kind `driver` in a recording (Q44).** Its proof is a recording of the C922 while a test hides its metadata
    node from the source.
11. **The camera time stamps win (Q45)** when the RECORD priority and the access of the source to its own metadata
    node cannot both work. The app then only warns when another program changes a control. This changes rules 5 and 10
    of [ADR-AA4X](AA4X-decisions-of-the-user-on-exclusive-access-of-a-camera.md) for that case.
12. **Agents (Q43).** The user: "use as many agents as you want, just ensure they're using worktrees and not stepping
    on each other's toes." Only one agent uses the cameras at a time.
13. **The product branch (Q46).** `dom/native-jpeg-next` merges into the Linux branch at the start of each stage. The
    Linux work never changes `dom/native-jpeg-next` itself.
14. **The push (Q47).** The user gave a standing approval for `dom/linux-v4l2-source` only: push it to the fork, with
    no PR, after each stage passes its tests and its review, and start `test.yml` on it by hand.
15. **skellyspecs (Q33, Q38).** The runnable test and the golden files of the draft are written now and shown to the
    user. Nothing of skellyspecs is pushed before the user approves.

The rules of ADR-73SV:

- Rule 2 stays ([4.3.9](../../specs/unix-capture.md#439-the-time-stamp-of-the-camera-5f7e-4)). So do rule 3
  ([10.3](../../specs/unix-capture.md#103-not-verified)) and rule 8
  ([req 3.8](../../specs/camera-requests.md#38-the-usb-controller-and-the-usb-connections)).
- Rule 5: the recorder writes the kind of time.
  [ADR-D4FK](D4FK-the-kind-of-time-of-a-frame-goes-with-the-frame.md) replaces its form: the kind is in the flags of each
  row ([recorder.md 7.8](../../specs/recorder.md#78-the-kind-of-time-of-sample_ns)), not in a footer line.
- Rule 4: all Linux work stays on one branch. Rules 1 and 14 replace the rest.
- Rule 6: the proof stays ([10.2](../../specs/unix-capture.md#102-not-built)). Rule 1 replaces its merge condition.
- Rule 7 stays: the bandwidth tests of the suite, and T-UNX-138
  ([6.3](../../specs/unix-capture.md#63-linux-fake-tests-step-7a)). Rule 8 gives the cameras on the hub.
- Rules 7 and 2 replace rules 9 and 10. Rules 1 and 11 are complete.

## Reason

- The laptop stopped hard two times with no known cause. Thus rule 6 limits the load of a run.
- The recorder change is also for Windows. Thus the test list has a certify run on Windows.
- The certify checks need the facts of the work before them.

## Consequences

- The Linux branch lives longer, so each stage starts with the merge of rule 13.
- A recording stores the kind of time in the flags of each row (Q48,
  [ADR-D4FK](D4FK-the-kind-of-time-of-a-frame-goes-with-the-frame.md)).
