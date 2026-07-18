# Third-Party Notices

This project uses third-party Python packages. Review exact installed versions before each external release.

## Runtime Dependencies

- PyQt5: Qt/Python GUI binding. Closed-source commercial distribution may require a PyQt commercial license from Riverbank Computing.
- pyqtgraph: plotting UI library.
- pyserial: serial port access.
- numpy, scipy, pandas, openpyxl: numerical and Excel processing.
- cryptography: protected algorithm payload loading.

## Driver Handling

CP210x/USB serial drivers are not bundled by default. Install drivers from the device/chip vendor's official download page or from an authorized installer package.

## Release Rule

Do not ship a closed-source commercial build until PyQt licensing and driver redistribution terms have been confirmed.

