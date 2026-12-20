---
name: kryterium-test-najpierw
description: 'Test-first for one acceptance criterion A<n> of a homelab Linear issue - writes a failing `unittest` test from the criterion (ideally „Zakładając …, gdy …, wtedy …”), commits it red, implements until it is green, and returns the evidence line `A<n>: test <name> czerwony @<sha1> → zielony @<sha2>` for the PR „Weryfikacja”. Use it whenever an issue''s „Kryteria akceptacji” describes script or code behaviour and you are about to implement it, or the user says „test najpierw”, „TDD”, „najpierw czerwony test”, „Zakładając/gdy/wtedy” or asks for red-green evidence - even if they only say „zrób A2”. Stops and asks when there is no criterion; returns an `N/A:` line, without a test, for a criterion that needs a host or a live run. Not for checking finished work before a done claim (skill verification-before-completion).'
---

# Criterion → red test → green code → evidence line

Input: the issue (id or text) and the criterion number n. Output: exactly one evidence line (template at the end) plus a status. One criterion per run; for several, run the steps once per criterion.

Why: `.ai/platform/engine/pr-flow/kod/kryteria-dowody` and the review count a criterion as met only with evidence. A test that was seen failing before the code existed proves the test checks the behaviour, not the implementation that happened to be written.

## Steps

1. **Find the criterion.** Read the issue's section „Kryteria akceptacji”; A<n> is the top-level bullet whose label is `A<n>` (`A3:`, `A3.`, `**A3**`) when every bullet has its own label, else the n-th top-level bullet (continuation lines belong to it), as `.ai/platform/engine/pr-flow/kod/kryteria-dowody` numbers them. No section, no bullet n, or a criterion too vague to assert (no observable result): **stop**. Write nothing, commit nothing, and ask for one bullet in this form:
   `* Zakładając <stan>, gdy <akcja>, wtedy <obserwowalny wynik>.`
   Status `zablokowane: brak kryterium A<n>`.

2. **Decide if a repo test can check it.** A criterion is out of scope for a test when its result exists only on a host or in a live run: a service on a PVE guest, `ssh pve-op …`, a backup after the night, a router reservation, a deploy. Then write no test, change no host, and return
   `A<n>: N/A: <why it needs a host or live run; how it will be checked after deploy>`
   with status `gotowe` for this criterion. Don't try to reach the host to make it testable.

3. **Write the test.** `unittest` only, no new dependencies (no pytest, behave, Cucumber). Put it in the existing test file next to the code (`scripts/<area>/test_<module>.py`, scripts without `.py` load with `SourceFileLoader` as the neighbours do), else create that file. One test method, name `test_<what_then_says>` in English snake case. Map the criterion: *Zakładając* → setup (temp files, fixture text), *gdy* → one call, *wtedy* → the assertions. Mention the issue and A<n> in a comment.

4. **See it red, for the right reason.** Run only this test (`python3 -m unittest <file> -k <name>`). It must fail with an assertion (or the missing function/flag the criterion asks for), not a syntax, import or fixture error in the test itself; fix the test until it fails for the right reason. If it already passes, the behaviour exists and there was no red state: commit the test anyway (`test(<scope>): cover A<n> … (HOM-xx)`) and return ``A<n>: `python3 -m unittest <file> -k <name>` → OK @<sha> (zachowanie już istniało)`` instead of the red-green line; never write `czerwony` for a red you did not see.
   Commit only the test: `test(<scope>): red test for A<n> <short> (HOM-xx)` → `<sha1>` (`git rev-parse --short HEAD`).

5. **Make it green.** Change the code, not the test. Run the test, then the whole test file. At most **3 attempts** (an attempt = an edit followed by a test run that still fails). After the third failure stop: keep the red commit, don't weaken, skip or delete the test, and report `zablokowane: <last failure, one line>`. Fixing a genuine mistake in the test counts as an attempt and needs a new red commit first.
   Green: commit the code `feat|fix(<scope>): <short> (HOM-xx)` → `<sha2>`.

6. **Return the evidence line** and the status, nothing else.

## Where it runs and CI

- The red commit is a local commit on the PR branch. Push only after step 5 is green: CI runs on the branch head, so the red commit never lands alone and never reaches `main` red. Don't push between step 4 and 5.
- Requires: Linux with `python3` (stdlib `unittest`) and `git`; CT 103, CT 104 and the owner's laptop (WSL Debian since 2026-11-28) all qualify. On a host without them, move the commits to CT 104 with a `git bundle` and run the tests there; a bundle keeps the SHAs, so the evidence line stays valid.
- Never amend or rebase the red commit away after it is pushed: the evidence points at it.

## Output template

Exactly one line for the PR „Weryfikacja”, then one status line:

```
A<n>: test <test_method_name> czerwony @<sha1> → zielony @<sha2>
Status: gotowe | zablokowane: <reason>
```

For a host-only criterion the first line is `A<n>: N/A: <reason>`; when blocked at step 1 there is no evidence line, only the question and the status.

**Example.** Criterion A2: „Zakładając plik z dowodem `test x czerwony @1234567 → zielony @7654321`, gdy uruchomię `kryteria-dowody`, wtedy A2 nie ma znaleziska.” →
```
A2: test test_red_green_evidence czerwony @b0912bc → zielony @e48d037
Status: gotowe
```
