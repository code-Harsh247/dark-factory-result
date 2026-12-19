# Stage 1 verification

Commit `08510563dcc5335549ef94df1c1e10c7b2f073d2` passed the HTTP acceptance suite and all eight Stage 1 checks in the isolated harness. The Docker build ran from the clean clone's `stage-1/` folder. Both manual containers had 2 vCPU and 3 GiB limits. The HTTP suite verified kill-and-restart replay, import/export, 50 concurrent retries and the documented maximum fleet fixture.

The held input file was absent. The objective check used ten generated quarters (seeds 41–50) and audited the section-14 starting-policy run and the candidate run for each quarter. Candidate loss fell in all ten quarters. Mean score was 30.32, with a range of 19.4–41.7.

- `C:/band-work/checks/verifier-build-08510563.log`
- `C:/band-work/checks/verifier-http-08510563.log`
- `C:/band-work/checks/verifier-objective.log`
- `C:/band-work/checks/verifier-run-08510563/report.json`
