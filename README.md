<p align="center">
  <img src="src/pydesktools/assets/logo.png" width="128" alt="PyDeskTools logo">
</p>

<h1 align="center">PyDeskTools</h1>

<p align="center"><strong>Your everyday image and JSON utilities, in one private offline desktop app.</strong></p>

<p align="center">
  <a href="README.zh-CN.md">简体中文</a> ·
  <a href="https://github.com/openHacking/PyDeskTools/releases">Download</a> ·
  <a href="docs/plugin-sdk.md">Build a plugin</a>
</p>

<p align="center">
  <a href="https://github.com/openHacking/PyDeskTools/releases"><img alt="GitHub release" src="https://img.shields.io/github/v/release/openHacking/PyDeskTools?include_prereleases&sort=semver"></a>
  <a href="https://github.com/openHacking/PyDeskTools/actions/workflows/ci.yml"><img alt="CI status" src="https://github.com/openHacking/PyDeskTools/actions/workflows/ci.yml/badge.svg"></a>
  <a href="LICENSE"><img alt="MIT license" src="https://img.shields.io/github/license/openHacking/PyDeskTools"></a>
  <img alt="macOS arm64, Windows x64, Linux x64" src="https://img.shields.io/badge/platform-macOS%20arm64%20%7C%20Windows%20x64%20%7C%20Linux%20x64-2f81f7">
  <img alt="Offline first" src="https://img.shields.io/badge/runtime-offline-238636">
</p>

![PyDeskTools home screen](docs/assets/pydesktools-home.png)

PyDeskTools runs locally without a PyDeskTools account. Version 0.3.0 adds Git
Overview. Pushing contacts the configured Git remote using your local Git credentials.

If PyDeskTools saves you time, a GitHub star helps other people discover it.

## What you can do

| Tool | Capabilities |
| --- | --- |
| **Image Compressor** | Batch-compress JPEG, PNG, and WebP; preview results; resize; preserve metadata; retry only failed items. |
| **JSON Tools** | Format or minify without losing large integers or decimal precision; import UTF-8 files; copy and export complete results. |
| **Port Manager (new in source builds)** | Inspect local TCP listeners, search projects and processes, and stop one service at a time. |
| **Git Overview (source builds)** | Import local folders from a VS Code workspace or add repository roots. Filter uncommitted changes and commits ahead of the local upstream. Double-click to open VS Code or select a file to inspect its read-only diff. Stage or unstage individual files and commit the selected repository’s index locally. Confirm Push separately to send commits to the configured upstream branch. |

Use the sidebar, search, command palette, file picker, or drag and drop. English and
Simplified Chinese, light/dark appearance, plugin lifecycle controls, and a private
local data directory are built in.

Closing the main window keeps PyDeskTools available from the Windows notification
area, macOS menu bar, or a supported Linux system tray. Use the tray menu or `Ctrl+Q`
(`Command+Q` on macOS) to quit the application completely.

## Download v0.2.0

PyDeskTools 0.2.0 is an experimental pre-release. Download only from the
[official GitHub Releases page](https://github.com/openHacking/PyDeskTools/releases).

| Platform | Artifact | Support and trust |
| --- | --- | --- |
| macOS 14+ on Apple silicon | `PyDeskTools-0.2.0-macos-arm64.dmg` | Developer ID signed beta, not notarized. Drag the app to Applications; first launch may require **Open Anyway** in Privacy & Security. |
| Windows 10/11 x64 | `PyDeskTools-0.2.0-windows-x64-unsigned.exe` | **Unsigned beta.** Windows SmartScreen may warn. Verify the SHA-256/provenance before running. |
| Linux x64 | `PyDeskTools-0.2.0-linux-x86_64.AppImage` | First-release support for X11 and XWayland on distributions compatible with Ubuntu 22.04. Native Wayland is not certified. |

On Linux, make the download executable before opening it:

```sh
chmod +x PyDeskTools-0.2.0-linux-x86_64.AppImage
./PyDeskTools-0.2.0-linux-x86_64.AppImage
```

Every release includes `SHA256SUMS.txt`, per-platform build manifests, third-party
license notices, and GitHub artifact attestations. Verify provenance with:

```sh
gh attestation verify PyDeskTools-0.2.0-PLATFORM -R openHacking/PyDeskTools
```

## Why it is trustworthy

- **Offline by design:** the shipped tools and their Python dependencies are bundled;
  documents and images stay on the device.
- **Explicit plugin boundary:** plugins run in separate Python processes and separate
  environments. This isolates dependencies and lifetime, but it is not an OS security
  sandbox—third-party plugins run with your user permissions and require consent.
- **Auditable releases:** native packages are built on their target operating systems
  from pinned sources, checked hashes, immutable tags, and least-privilege CI jobs.
- **Plain licensing:** the application is MIT licensed. Bundled dependency licenses and
  notices ship with every installer.
- **Honest limits:** 0.2.0 has no online catalog, automatic updater, screenshot tool, or
  certified Intel Mac/ARM Windows/ARM Linux build.

Read the [security policy](SECURITY.md), [architecture](docs/architecture.md), and
[implemented API](docs/implemented-api.md) for the exact boundary.

## Develop from source

Development requires Python 3.13+ linked to Tcl/Tk 9 and PyDeskUI 0.2.x. The packaged
plugin worker uses a separate pinned CPython 3.13 runtime. Start with the
[development guide](docs/development.md); release builders and signing requirements
are documented in the [release guide](docs/build-release.md).

```sh
python scripts/plugin_projects.py install
python scripts/fetch_runtime.py --target macos-arm64 --output build/plugin-runtime/macos-arm64
python scripts/build_bundles.py --target macos-arm64 \
  --runtime-source build/plugin-runtime/macos-arm64/python
python -m pytest
python -m pydesktools
```

Contributions are welcome. Please read [CONTRIBUTING.md](CONTRIBUTING.md) and the
[Code of Conduct](CODE_OF_CONDUCT.md) before opening a change.
