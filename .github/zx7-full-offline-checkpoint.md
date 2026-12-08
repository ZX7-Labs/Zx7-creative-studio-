# ZX7 full offline CI checkpoint — mechanism, NOT a status ledger

The canonical G1 draft PR #356 must pass **all 30** independently executed,
exact-HEAD offline/installed/native/physical `pull_request` workflows before
consideration of a separately authorized synthetic NVIDIA model trial.

Every mandatory workflow lists this file as an additional `paths` trigger.
On a **meaningful stable integration candidate**, update the checkpoint reason
once to request the whole 30-workflow matrix at that precise source commit.
Do not keep bumping this file to hide failures, manufacture green, or trigger
duplicate matrices while jobs are in progress.

This file does not certify model decisions, sound semantics, artistic quality,
A–L professional acceptance, secrets, owner media, a main merge or release.
The exact-source workflow/job validator remains a separate mandatory gate.
No hosted model runs on ordinary pull requests.

Checkpoint reason (2026-12-08):
Close the previously observed 29/30 G1 fanout gap caused by path-filtered
native visual authorship, after integrating source-bound per-job CI checks.
