CARD: acceptance
SEAT: gate
STAGE: 2
COMMIT: 61932e92173a654ed87d0ff61760187bb27d37ea
CHECKS_COMMIT: 66466c31919c40afc1047b5fac1cb879d6ba6c65
VERIFIER: factory/stage-2/13-verdict-verifier.md
FALSIFIER: factory/stage-2/14-verdict-falsifier.md
CHECKS:
- verdicts name the same commit and the same checks: yes
- commit is head of stage-2/build, checks are head of stage-2/verify: yes
- commit changes only stage-2/, checks change only acceptance/: yes
- working tree clean: yes
- commit and checks merged into main without squash: yes
OPEN: none
MERGE: gate
AT: 2026-12-20T01:53:40Z
