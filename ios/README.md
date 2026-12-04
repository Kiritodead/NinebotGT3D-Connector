# iPhone build and AltStore distribution (no Mac required locally)

The Windows desktop app cannot run on iPhone, so `NinebotGT3D` here is a separate native iOS app using Apple's CoreBluetooth. This read-only version scans nearby BLE devices, connects to a selected device, discovers services and characteristics, reads readable characteristics, masks serial numbers, and retries dropped connections. It intentionally never writes or subscribes to notifications. It requires iOS 16 or newer.

**Distribution note:** the built IPA is for AltStore Classic. AltStore PAL requires an Apple-notarized app/ADP and marketplace listing; this project is not notarized and must not be listed as PAL-compatible. The published website now states this and links the Bluefy web client as an alternative.

## Build using GitHub's hosted Mac

1. Put this project in a **public GitHub repository** (a private repository can build, but public AltStore source links cannot download from it without authentication).
2. Push changes to GitHub. Open **Actions → iOS AltStore build → Run workflow**. GitHub builds it on a hosted macOS runner; no Mac is needed on your end.
3. The current public release is [v1.0.1](https://github.com/Kiritodead/NinebotGT3D-Connector/releases/tag/v1.0.1), with the fixed IPA attached. Future releases use the same release workflow.
4. The deployed [download site](https://kiritodead.github.io/NinebotGT3D-Connector/) links to AltStore Classic and to the Bluefy web client. The Pages workflow refreshes the AltStore feed after a release build.

## Important signing and hardware limits

- This workflow produces an **unsigned** IPA. It is intended for AltStore Classic, which uses AltServer to sign/install the IPA. AltStore PAL will reject this source/app because PAL requires Apple notarization and an ADP marketplace package. Do not put Apple ID passwords or signing certificates in this repository.
- GitHub Actions can compile the app, but only a real iPhone and GT3D can verify Bluetooth discovery, permissions, connection, and GATT behavior. iOS may also show an identifier that differs from Windows.
- GitHub Actions builds the project with Xcode, but only a real iPhone and GT3D can verify Bluetooth discovery, permissions, connection, and GATT behavior. iOS may also show an identifier that differs from Windows.

## Local Mac build (optional)

Install Xcode and XcodeGen, then from `ios/NinebotGT3D` run `xcodegen generate` and build the `NinebotGT3D` scheme for an iPhone. The checked-in workflow uses the same manifest and build settings on GitHub's hosted Mac.
