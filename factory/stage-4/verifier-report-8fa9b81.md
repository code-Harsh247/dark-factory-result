# Stage 4 verification

The fresh build passed the HTTP suite, live Stage 3 migration, browser dashboard and all four isolated harness stages. The direct probes confirmed that a flag preserves `since: 0` in its response and in day-zero history, and that a valid range combined with severity 101 returns 422 and leaves the advisory intact.

The held input file was unavailable. All ten generated quarters (seeds 71–80, standard and interrupted profiles) passed audit and beat the starting policy, averaging 47.71 points.

- `C:/band-work/checks/v4r-http.log`
- `C:/band-work/checks/v4r-dashboard.log`
- `C:/band-work/checks/v4r-objective.log`
- `C:/band-work/checks/verifier-run-8fa9b81/report.json`
