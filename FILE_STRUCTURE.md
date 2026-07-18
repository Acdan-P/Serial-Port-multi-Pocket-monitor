# PocketMon v4.3 public source layout

The GitHub source is the V1-only public edition. The private local edition
contains additional production algorithms and is not included here.

## Runtime

- `pocketmon_v41_secure.py`: PyQt5 application, serial input, plotting, import/export, and V1 result display.
- `algorithm_engine.py`: public V1 implementation used to build the protected payload.
- `algorithm_payload.py`: generated protected V1 payload for the packaged runtime.
- `algorithm_provider.py`: protected algorithm entry point.
- `protected_algorithm_loader.py`: decrypts and loads the payload at runtime.
- `serial_tool.py`: serial-port diagnostic utility.

## Build and validation

- `build_protected_algorithm_payload.py`: generates the V1-only payload.
- `PocketMon_v43.spec`: PyInstaller configuration.
- `build_v43_secure.bat`: release build entry point.
- `test_v41_reliable.py`: reliability regression tests.
- `test_v43_multichannel_parser.py`: serial parser regression tests.

## Release boundary

Do not publish the private local source tree, private algorithm payloads, or
private production build artifacts together with this public repository.
