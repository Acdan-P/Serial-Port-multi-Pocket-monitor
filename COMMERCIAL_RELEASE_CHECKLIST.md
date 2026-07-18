# Commercial Release Checklist

Minimum checks before external commercial distribution:

- [ ] Confirm PyQt5 commercial license, or migrate away from PyQt5.
- [ ] Confirm all dependency licenses for the exact frozen package versions.
- [ ] Do not bundle CP210x driver ZIP files unless redistribution terms are approved.
- [ ] Confirm intended-use wording does not claim clinical diagnostic use without validation and approval.
- [ ] Confirm exported sample metadata handling is acceptable for the deployment environment.
- [ ] Build from a clean tree and verify `dist/`, `build/`, `*.zip`, `*.xlsx`, and local settings are not committed.

