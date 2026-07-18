# PocketMon v4.3 public edition update

This GitHub branch is the public V1-only edition of PocketMon v4.3.

## Included

- Multi-port serial monitoring and manual Connect/Disconnect workflow.
- Real-time and imported plotting, batch import, Page board, and window state display.
- Excel export with raw data, V1 result, Sample/Reagent/Program metadata, and plot image.
- CP210x driver installation guidance without bundling third-party drivers.
- Protected V1 payload loading for the packaged runtime.

## Private-only algorithms

Additional production algorithms, payloads, legacy research copies, and related
documentation are intentionally excluded from this GitHub branch. They remain
available in the local private release source.

## Build note

Run `build_protected_algorithm_payload.py` before the PyInstaller build when
the public V1 algorithm source changes. The resulting `algorithm_payload.py`
is generated output and must not be replaced with a private payload.
