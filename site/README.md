# Download website

`index.html` is a static landing page. GitHub Actions deploys it to GitHub Pages and generates `config.js` plus a correctly repository-filled AltStore feed at `/altstore/source.json`.

## Publish it without a Mac

1. Push this project to a GitHub repository on the `main` branch.
2. In GitHub, open **Settings → Pages** and set **Build and deployment → Source** to **GitHub Actions**.
3. Run **Actions → Deploy download website → Run workflow** (or push a change under `site/`).
4. Open the Pages URL shown in the workflow deployment. The iOS button opens the AltStore source and the Windows button points to the latest release executable.
5. For the first release, publish the tag `v1.0.0` so it matches the iOS app's bundle version. The iOS and Windows release workflows run on hosted macOS/Windows machines and attach their files to that release.
6. After both release workflows finish, run **Actions → Deploy download website → Run workflow** once more. That refreshes the generated AltStore feed with the IPA URL and exact file size. The Windows download link uses the latest GitHub release directly.

The native IPA is for **AltStore Classic**, not AltStore PAL. PAL only distributes Apple-notarized apps as ADPs. The separate [Bluefy web client](bluefy/) uses Web Bluetooth to connect to the scooter and read services authorized by the browser; it cannot bypass iOS browser permissions or infer unknown vendor service UUIDs.

The repository must be public for an AltStore source and public download links that do not require GitHub sign-in. Builds and downloads are not available until the repository is hosted and a release workflow succeeds. For later app versions, update `MARKETING_VERSION` and `CURRENT_PROJECT_VERSION` in `ios/NinebotGT3D/project.yml` to match the release metadata.
