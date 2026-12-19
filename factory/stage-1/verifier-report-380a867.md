# Stage 1 verification

The clean clone at `380a867dad372985585aeeed687d2cb7c08f9e42` passed the HTTP acceptance suite and all eight isolated Stage 1 harness checks. The Docker build ran from the clone's `stage-1/` directory. The HTTP suite verified hard restart, replay, state transfer, 50 concurrent requests and the documented fleet volume.

The held input file was absent. The audited generated-quarter fallback measured seeds 41–50. Loss was lower than the section-14 starting policy on all ten quarters. The mean score was 30.32 and the range was 19.4–41.7.

- `C:/band-work/checks/verifier-build-380a867.log`
- `C:/band-work/checks/verifier-http-380a867.log`
- `C:/band-work/checks/verifier-objective-380a867.log`
- `C:/band-work/checks/verifier-run-380a867/report.json`
