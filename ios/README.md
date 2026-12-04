# iPhone build and AltStore distribution (no Mac required locally)

The Windows desktop app cannot run on iPhone, so `NinebotGT3D` here is a separate native iOS app using Apple's CoreBluetooth. This read-only version scans nearby BLE devices, connects to a selected device, discovers services and characteristics, reads readable characteristics, masks serial numbers, and retries dropped connections. It intentionally never writes or subscribes to notifications. It requires iOS 16 or newer.

## Build using GitHub's hosted Mac

1. Put this project in a **public GitHub repository** (a private repository can build, but public AltStore source links cannot download from it without authentication).
2. In `altstore/source.json`, replace every `OWNER/REPOSITORY` with the GitHub account or organization and repository name.
3. Push the files to GitHub. Open **Actions → iOS AltStore build → Run workflow**. GitHub builds it on a hosted macOS runner; no Mac is needed on your end.
4. The `.ipa` is available under that workflow run's **Artifacts** for 30 days. To create a stable download URL, create and publish the `v1.0.0` GitHub Release. The workflow attaches `NinebotGT3D.ipa` to that release.
5. After the iOS and Windows release workflows finish, run **Actions → Deploy download website** again. The generated feed then includes the latest IPA URL and size. Use the AltStore button on the deployed website to add the feed, then install the app through your AltStore setup.

## Important signing and hardware limits

- This workflow produces an **unsigned** IPA because there is no Apple developer signing identity or device provisioning profile in this project. The IPA is packaged for AltStore to process. Whether your AltStore edition accepts/resigns this build from a source feed depends on its signing setup; if it rejects it, signing or importing the IPA through the AltStore/AltServer flow is still required. Do not put Apple ID passwords or signing certificates in this repository.
- GitHub Actions can compile the app, but only a real iPhone and GT3D can verify Bluetooth discovery, permissions, connection, and GATT behavior. iOS may also show an identifier that differs from Windows.
- The project has not yet been built by Xcode. GitHub Actions will report compile/package errors in the run log. iOS deployment/signing and real-hardware testing are not claimed until that succeeds.

## Local Mac build (optional)

Install Xcode and XcodeGen, then from `ios/NinebotGT3D` run `xcodegen generate` and build the `NinebotGT3D` scheme for an iPhone. The checked-in workflow uses the same manifest and build settings on GitHub's hosted Mac.
