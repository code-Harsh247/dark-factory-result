# Stage 1 acceptance coverage

Checks commit `aab3cf0713203a20cdf042a86e701f0319fa2040` on `stage-1/verify`.

Run `python check.py URL RESTART_COMMAND` against a disposable clean-clone build. The restart command must kill and start the same container. Run `objective.py URL` using the harness Python with the exposure test directory on `PYTHONPATH`. Run the official harness in isolated mode as specified in the dispatch.

| Ledger | Check |
| --- | --- |
| R1 | Readiness probe, RUN.md build/start, isolated harness |
| R2 | volume, concurrent and isolated harness resource limits |
| R3 | contract kill/start and replay |
| R4 | contract stale/failed-day cases and concurrent exact day |
| R5 | contract invalid versions and numeric upgrade/range |
| R6 | contract invalid names and ASCII ordering |
| R7 | contract authorization/path/body/replay/staleness precedence |
| R8 | contract invalid and successful resets |
| R9 | contract caller permissions and tenant isolation |
| R10 | contract rotation and retired-token reuse |
| R11 | contract release and duplicate |
| R12 | contract publication and range/value validation |
| R13 | contract exploitation and duplicate flag |
| R14 | contract scan validation, ordering and replacement |
| R15 | contract deployment projection |
| R16 | contract changes and stable deadline |
| R17 | contract reads after plans |
| R18 | contract open/close/reopen and severity deadlines |
| R19 | contract filters, cursor and pagination; volume default limit |
| R20 | contract eligible upgrades, bounds and duplicate; objective world audit |
| R21 | contract exact risk at deadline and after |
| R22 | contract replay, refusal, rotation and conflicts; concurrent retries |
| R23 | contract invalid import and exported response restoration |
| R24 | concurrent exact day arithmetic and 50 requests |
| R25 | objective simulator and raw loss vs starting policy, using ten generated quarters when held inputs are absent |
