CARD: acceptance
SEAT: gate
STAGE: 3
COMMIT: e31d423c27a38dffd7627691fbc8325282cd4bb3
CHECKS_COMMIT: f56e2795a93469ec31afc2d91a99fd8d13949820
VERIFIER: factory/stage-3/09-verdict-verifier.md
FALSIFIER: factory/stage-3/10-verdict-falsifier.md
CHECKS:
- verdicts name the same commit and the same checks: yes
- commit is head of stage-3/build, checks are head of stage-3/verify: yes
- commit changes only stage-3/, checks change only acceptance/: yes
- working tree clean: yes
- commit and checks merged into main without squash: yes
OPEN: none
MERGE: gate
AT: 2026-12-20T07:43:39Z
