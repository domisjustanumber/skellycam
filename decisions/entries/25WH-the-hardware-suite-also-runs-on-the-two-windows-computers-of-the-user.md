# 25WH — The hardware suite also runs on the two Windows computers of the user

**Status:** absorbed into [`specs/windows-capture.md#169-the-hardware-suite-on-the-computers-of-the-user-u`](../../specs/windows-capture.md#169-the-hardware-suite-on-the-computers-of-the-user-u), 2026-12-24 (user, Q119, Q122, Q123).

## Decision

The user asked for this suite: "I also want you to put together a test suite that can run the same sort of tests that you
just ran here on Windows on exactly the same machine. So I'll leave all the cameras plugged in exactly as they are. At some
point we'll reboot the machine into Windows, and then you can run the Media Foundation version of all these tests [...] And
we'll do the same again on another Windows desktop machine and do all of the chasing of things there."

1. The hardware suite is an exception to the rule "Other systems only through certify" of `AGENTS.md`. It can run on the
   laptop of the user in Windows and on the Windows desktop of the user. Q123: "our project rules say other systems may only
   be tested through certify. May this test suite be an exception, only for this laptop in Windows and your Windows
   desktop?" The answer: "yes".
2. Each other computer gets only the certify run.
3. An agent session runs in Windows on the laptop. The suite also starts with one command. Q119, answer: "yes I can start
   claude for you in Windows".
4. The desktop first gets the same four cameras, then more cameras at the same time. Q122: "I have more ports on the
   desktop, so you can have even more cameras at the same time". Thus the set of cameras must not be fixed.
5. A choice of the agent, not of the user: a value that a system cannot measure is null, is listed, and is never a fault.
   The verdict of such a run is "NO FAULT FOUND" with the names of these values.
6. A choice of the agent, not of the user: the step C4 does not run on Windows. It counts corrupt images, and Windows gives no
   mark of the driver on them. Of 10 images that the Linux driver marked, the start and end marks of the JPEG were good in all
   10, and libjpeg gave a warning for 3 (10 images, one evening, this laptop). The verdict on Windows says that most
   corrupt images are not seen.

## Reason

- The rule exists because an agent cannot work on the other system. Here an agent works on that system, so it sees the
  output and can chase a fault.
- The certify run is for the computers of other people.
- The same laptop with the same cameras and ports shows what the operating system changes.

## Consequences

- A result of the suite is a fact about one computer. It does not verify a fact for other Windows computers.
- The kit text of the rule does not change.

## Alternatives rejected

- Copy the runs into a second set of files for Windows. Then the two systems would not have the same checks, and nobody
  could compare their results.
- Change the kit text. The exception is for two computers of one person, and other repositories do not need it.
