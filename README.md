# PocketMon v4.3.1 Secure

PocketMon is a Windows desktop tool for serial data collection, real-time fluorescence plotting, historical Excel import, sample metadata entry, and Excel export.

## Commercial Use Status

This repository is provided as proprietary source code. All rights are reserved unless a separate written license agreement says otherwise.

Before distributing a closed-source commercial build, confirm:

- PyQt5 commercial licensing is in place, or migrate the UI layer to a commercial-friendly Qt binding.
- Third-party notices in `THIRD_PARTY_NOTICES.md` are reviewed.
- Device drivers are installed from the chip vendor's official source; driver archives are not bundled in the production package.
- The product label and user documents match the intended regulatory use.

## Intended Use

PocketMon is intended for research, development, production monitoring, and experiment record support. It is not a standalone clinical diagnostic decision system unless separately validated, labeled, and approved for that use.

## Production Packaging

Use `PocketMon_v43.spec` to build the application. The build excludes local output files, packaged archives, backups, and driver ZIP files.

## Privacy

Exported Excel files may contain sample metadata entered by the user. See `PRIVACY_NOTICE.md`.

