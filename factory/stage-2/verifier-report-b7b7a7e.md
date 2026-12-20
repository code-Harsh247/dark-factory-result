# Stage 2 verification

The clean-clone Docker builds and capped service containers passed the HTTP suite, including the inherited contract, migration from the live Stage 1 service, and durability after a forced restart. The dashboard passed the browser checks in WSL Chromium. Stage 1 files match the accepted revision. The isolated harness passed Stage 1 and Stage 2.

The held input file was absent. The audited generated-quarter runs (seeds 51–60) each beat the extended starting policy. Mean score was 25.67, with scores from 12.6 to 37.7.

- `C:/band-work/checks/v2-http.log`
- `C:/band-work/checks/v2-dashboard.log`
- `C:/band-work/checks/v2-objective.log`
- `C:/band-work/checks/verifier-run-b7b7a7e/report.json`
