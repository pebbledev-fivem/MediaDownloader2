# MediaDownloader 1.0.0

A fresh desktop app for saving YouTube video/audio that you own or have permission to download. Windows x64 and macOS (Apple Silicon and Intel) builds are supported by the supplied build workflow. Linux source mode is also included on a best-effort basis.

## Features

- Paste a YouTube video URL, select the destination, and click **Download MP3** or **Download MP4**.
- MP3 encoding: 128, 192 or 320 kbps. A high encoding bitrate does not restore quality lost in the original audio.
- MP4 resolution cap: 720p, 1080p or 2160p (4K) when available. The source determines actual resolution and codecs. Some 4K videos may require a newer playback device.
- Progress, cancellation, activity log, remembered settings and an Open folder button.
- Automatic setup of yt-dlp, Deno, FFmpeg and FFprobe in a per-user directory. First launch requires internet access and may download substantial helper files. No admin rights or separate Python installation are required for a packaged build.
- yt-dlp checks for updates on launch, after 24 hours while open, and before downloading if the previous successful check is stale. Failed update checks use the existing engine when possible. A manual **Update engine** button forces a check. Uses the official nightly channel, recommended by yt-dlp for regular users; nightly updates can also introduce regressions.
- Deno is installed at its current stable release during first setup; FFmpeg/FFprobe are pinned to 6.1.1, with published SHA-256 checksums. They do not auto-update in this version. To refresh Deno, close the app and remove only the deno executable from the tools directory, then launch again.
- Single video at a time; no playlist downloads, browser cookie extraction, DRM bypass, account sign-in or telemetry. YouTube may still limit downloads, and no downloader can guarantee uninterrupted access.

## Windows: run or build

1. Extract the source archive. Install 64-bit Python 3.12 from https://www.python.org/downloads/ if you are building locally. Include the Python launcher (`py`).
2. To try source mode, open PowerShell in the project folder and run `py -3.12 -m pip install certifi` then `py -3.12 main.py`.
3. To create the standalone executable, double-click `build_windows.bat` (or run it from a terminal to retain output). The result is `dist\MediaDownloader.exe`.
4. Run the EXE. The first launch installs the media helpers; subsequent launches check for engine updates. The EXE is unsigned; Windows may display a reputation warning. Do not disable security software.

## macOS: build without owning a Mac

Use the included GitHub Actions workflow. No paid Apple developer account is required to build an unsigned test app.

1. Create a repository at https://github.com/new and upload the contents of this project, including the hidden `.github/workflows/build.yml` file. A Git push is the most reliable way to include hidden folders. See below.
2. Open the repository's **Actions** tab, choose **Build desktop apps**, then **Run workflow**. If asked, enable Actions first. The workflow must be on the default branch to run manually.
3. After the jobs succeed, open that workflow run and download the appropriate artifact: `MediaDownloader-macOS-AppleSilicon` (M-series) or `MediaDownloader-macOS-Intel` (Intel). A Windows x64 artifact is also produced.
4. Extract the downloaded artifact, then the inner macOS ZIP. Move `MediaDownloader.app` to Applications and launch it. It installs the appropriate helpers automatically. The app is not Developer ID signed or notarised; macOS may block it until the recipient reviews it. For a trusted copy, follow Apple's guidance in System Settings > Privacy & Security if Open Anyway is available: https://support.apple.com/en-au/102445. Do not disable Gatekeeper globally. A publicly distributed app should be signed and notarised.

If you have Git installed on Windows, run these commands in the extracted project directory, substituting your repository URL:

```sh
git init
git add .
git commit -m "Initial MediaDownloader build"
git branch -M main
git remote add origin https://github.com/YOUR-USERNAME/YOUR-REPO.git
git push -u origin main
```

For a local Mac build, install Python 3.12 from python.org (with Tk support), then run `bash build_mac.sh` in Terminal. The `.app` and a distribution ZIP are in `dist/`. The app architecture matches the Python installation used for the build; build separately on native ARM64 and x86_64 for best compatibility. macOS minimum version depends on the packaged Python/Tk and helper versions; macOS 15 is the CI build target.

## Files and troubleshooting

- Windows helpers/settings: `%LOCALAPPDATA%\MediaDownloader`
- macOS helpers/settings: `~/Library/Application Support/MediaDownloader`
- Download destination defaults to Downloads, and is editable.
- If YouTube stops working, click Update engine, then retry. If an update fails, inspect the activity log; rate limits or blocked network access may temporarily prevent checks.
- To repair a corrupted helper, close the app and remove the corresponding executable from `tools`, then reopen. Removing the entire `tools` directory forces fresh setup. Your saved media is not stored there.
- Cancel may leave partial media files in the destination; retrying may resume them. Existing media is not intentionally overwritten.
- No automatic update of the desktop interface itself is implemented. Rebuild or replace the app when a new project version is available.

## Development and tests

`python -m unittest discover -s tests -v` runs offline tests for URL validation, target selection, command generation, integrity checking, update fallback, progress parsing and subprocess handling. The code was syntax-checked and the GUI initialised under Linux/Xvfb; no actual YouTube download, helper installation, native Windows build, or native macOS build was run in the creation environment. The supplied CI workflow builds and runs tests on all three target configurations when you execute it.

## Dependencies and sources

The app downloads separate executables directly from their upstream release hosts at runtime; no third-party binaries are included in this source ZIP. Review their licence terms before redistributing them, especially FFmpeg GPL builds. Sources and licences:

- yt-dlp / nightly channel: https://github.com/yt-dlp/yt-dlp and https://github.com/yt-dlp/yt-dlp-nightly-builds
- Deno: https://github.com/denoland/deno
- FFmpeg / FFprobe: https://ffmpeg.org/ and https://github.com/eugeneware/ffmpeg-static/releases/tag/b6.1.1
- PyInstaller: https://pyinstaller.org/

Use the app only for content you are authorised to download, in compliance with copyright law and relevant platform terms.
