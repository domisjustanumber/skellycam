# A3FW — No change of the open order for a killed camera process, and no second check of the controls

**Status:** proposed, 2026-12-24 (agent; commit to dom/meta-node-first).

## Decision

**The words of the user** of 2026-12-24 are in quotes.

- Q87, "yes" to: "should I open the timestamp stream before the video, so a killed process also closes in the safe order? The
  design gets reviewed first."
- Q90, "yes" to (a part of the question): "re-check a camera's settings after a USB reset at start, add a user guide note that
  Chromium resets camera controls, and correct the spec where this research proved it wrong"

**The choices of the agent**, after the design and its review:

1. **The code of the open and of the close does not change** (Q87). The timestamp stream (the metadata node) is not opened
   first. A killed process already closes in the safe order while the camera streams: the video before the metadata node.
2. **Two tests guard that order**: T-UNX-183 and T-UNX-184. They run on Linux with the fake system and open no camera.
   [`specs/unix-capture.md`](../../specs/unix-capture.md#437-close) 4.3.7 gives the two facts that the order rests on.
3. **The cases with the other order stay as weak points** ([10.1](../../specs/unix-capture.md#101-weak-points)).
4. **The source makes no second check of the controls after a USB reset** (Q90). The code is already right for it (A-20 of the
   spec). The case that a second check cannot find is a weak point (10.1).
5. **The user guide says that Chromium sets the settings of a camera to their defaults**, and that the lock refuses this while
   SkellyCam has the camera open.
6. **A-10 of the spec** says which kernel has the two corrections of the `sequence` count.

## Reason

- **Why Q87 is not carried out word for word.** The question had a wrong premise: that the node that is opened last is
  released first. The kernel releases the node with the highest file number first, and each buffer map of Python holds one more
  number. The source maps the video buffers last, so the video has the highest number. The aim of Q87 is thus already
  reached while the camera streams. To open the metadata node first does not change which node has the highest number.
- In a bandwidth try of the close, a kill releases the metadata node first. By reading of the kernel source, the driver then
  has no metadata buffer that the fault could use. The spec gives the reason and the one limit of it (10.1).
- Each change of the open or the close adds a risk to a path that works on the real cameras.
- **Why Q90 needs no code.** The USB reset of a camera that was idle comes at `S_FMT` or at a later wake before the video
  starts. The source reads and sets the controls after the first frame, and a camera that streams stays awake. When the driver
  fails to write a control again, a second read gives the value from the memory of the driver, not from the camera.

## Consequences

- The safe order rests on the `mmap` of the pinned Python version and on the order of the maps. A new Python version or a
  change of the open must pass T-UNX-183.

## Evidence

- T-UNX-183 on Ubuntu 26.04, kernel 7.0.0-48-generic, Python 3.13.18, 10 runs with the same result. Each of the 11 kills in
  the open and while the camera streams released the video first. The two kills in the bandwidth tries released the metadata
  node first.
- The same test failed when `V4L2System.mmap` got `trackfd=False`, and when the source set up the metadata node after the video
  maps. The two changes were made for the check only.
- The changelog of the package `linux-modules-7.0.0-48-generic` lists "media: uvcvideo: Fix sequence number when no EOF" and
  "media: uvcvideo: Fix buffer sequence in frame gaps" under 7.0.0-38.38. The source of the Ubuntu kernel was not read.
- Chromium
  [sets the controls to their defaults](https://github.com/chromium/chromium/blob/df9937f17f8e27c1580cae0f9ceacc1bf50c06ec/media/capture/video/linux/v4l2_capture_delegate.cc#L358)
  right after it opens a camera. This was read, not run.
- Not shown: that the wrong order causes the fault on a real camera. No test tries that, because it could stop the computer.

## Alternatives rejected

- **Open the metadata node first.** It does not decide the order. A camera that is in use or not allowed would also get an open
  of its second node.
- **Maps that hold no file number (`trackfd=False`), and a video number that the source moves above the metadata node.** It
  covers each case of 10.1, also the bandwidth tries. It changes the open of each camera for a case with no known harm.
- **Write each control at each open.** It is the only cure when the driver fails to write a control again. It adds up to three
  control requests to each open, and no such failure was seen.

## Not repeated

- `trackfd=False` alone is worse than no change: the metadata node is then released first at each kill.
