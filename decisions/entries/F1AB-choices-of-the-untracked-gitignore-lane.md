# F1AB — Choices of the untracked `.gitignore` lane: the pathspec of call 4, the case of the name, the versions

**Status:** proposed, 2026-12-07 (agent of the lane `dom/untracked-gitignore`; the user did not decide these
choices).

## Decision

These choices build the decision of the user Q1212
([ADR-1W8K](1W8K-decision-of-the-user-an-untracked-gitignore-is-a-change-q1212.md)) in
[`specs/certify.md`](../../specs/certify.md) 3.5.16, rule 9. Each item is a question; "yes" accepts it.

1. **No fifth call.** Call 4 gets one more pathspec, `:(top,glob,icase)**/.gitignore`. It lists each untracked
   `.gitignore` that a `.gitignore` line ignores, at each depth. Call 2 already lists an untracked `.gitignore`
   that no line ignores (tag `?`), and rule 1 already judges it with `allowed`.
2. **Judged with `allowed` in call 4.** A path of call 4 whose last name is `.gitignore` (no case) is class A
   unless it matches `allowed`. The other paths of call 4 keep `ignored_in_code`. Thus `.venv/.gitignore`,
   `.pytest_cache/.gitignore` and `.ruff_cache/.gitignore` stay class B. The `[shared]` pattern lists do not
   change.
3. **The hidden files need no rule.** The `.gitignore` file itself already makes the tree modified. Under an
   allowed folder it can hide only files of that folder (class B), or a file of `code`, which rule 8 covers.
4. **No case.** On Windows git obeys `tools/.GITIGNORE`. Thus the pathspec has `icase` and `judge` compares the
   name with `casefold`.
5. **No exception for an ignored folder.** An untracked `.gitignore` in a folder that a committed `.gitignore`
   already ignores (for example `lib/sub/.gitignore`) is class A too. It is the simplest rule, and Q1212 names no
   exception.
6. **Versions.** The cases file goes from version 1 to 2 (a new case, as its comment says). `version` of
   `[shared]` stays 1: Q1193 versions the allow-list, and the allow-list did not change; the commit of the report
   identifies the code. `version` of `[repo]` stays 1. The kit block of `certify-tree-rule.toml` does not change.

## Reason

Item 1 keeps four calls and one deadline. Item 2 keeps the pattern lists of the kit as they are. Item 3: the rule
needs no list of the hidden files, so the read stays one boolean. Item 4: a test showed that git on Windows obeys a
`.GITIGNORE`. Item 6: the field `tree_rule` names the version of the lists that judged the tree (Q1193).

## Evidence

On the Windows system of the lane, git 2.43.0.windows.1, temporary repositories in the scratch folder, not
committed:

- An untracked `tools/.gitignore` with `*` and a `tools/new.py`: call 2 lists neither file, and call 4 of today
  lists nothing. Thus the tree was clean. With the line `new.py` only, call 2 gives `? tools/.gitignore` (class A
  today). An untracked `skellycam/.gitignore` with `*`: call 4 of today lists it and `skellycam/new.py`.
- With the new pathspec, call 4 lists `.venv/.gitignore`, `docs/x/.gitignore`, `lib/deep/.gitignore` (in a folder
  that the committed `.gitignore` ignores) and `tools/.gitignore`.
- `tools/.GITIGNORE` with `*` (`core.ignorecase=true`) hides `tools/new.py` and itself from call 2. Call 4 lists it
  only with `icase`.
- On the main checkout of the lane machine, the new call 4 lists only `.pytest_cache/.gitignore`,
  `.ruff_cache/.gitignore` and `.venv/.gitignore`: all class B.

## Open work

See [open-work.md](../open-work.md).
