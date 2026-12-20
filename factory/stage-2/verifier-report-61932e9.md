# Stage 2 verification

The fresh clone at `61932e92173a654ed87d0ff61760187bb27d37ea` passed HTTP, live migration, browser dashboard, and both isolated harness stages. The direct HTTP check confirmed that Heron rejects JSON number `1.5` with `422 validation_failed` and accepts string `"1.5"`. Stage 1 files match the accepted revision.

The held inputs were unavailable. All ten generated quarters (seeds 51–60) beat the starting policy, averaging 25.67 points.

- `C:/band-work/checks/v2f-http.log`
- `C:/band-work/checks/v2f-dashboard.log`
- `C:/band-work/checks/v2f-objective.log`
- `C:/band-work/checks/verifier-run-61932e9/report.json`
