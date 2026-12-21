# Universal GA Autopilot v2.8.2 — private release project

A standalone desktop autopilot panel for X-Plane 12, using the native localhost UDP interface on port 49000. No FlyWithLua or telemetry bridge is required.

## V2.8.2 — visual hotfix
Replaces Aqua/native autopilot buttons with a consistent, Tk-drawn high-contrast theme. Active modes remain green, armed modes amber, inactive modes blue-grey; disconnected controls remain visibly disabled. Improves inactive annunciator legibility and uses platform-appropriate fonts. UDP commands, telemetry, gear warning, WAV and packaging workflow are unchanged.

## Build
Go to **Actions → Build Universal GA Autopilot → Run workflow**. Select all or just one platform. Three native jobs build independently; downloading an artifact yields only the release file inside GitHub's ZIP. Builds also run when a version tag starting with `v` is pushed or a commit on main explicitly includes `[build release]`. Ordinary commits skip all build jobs and consume no build-runner minutes. Artifacts expire after 14 days; download promptly.

| Platform | Release file |
|---|---|
| Windows x64 | `Universal_GA_Autopilot_v2.8.2_Windows_x64.exe` |
| Apple Silicon Mac | `Universal_GA_Autopilot_v2.8.2_AppleSilicon.dmg` |
| Linux x64 | `Universal_GA_Autopilot_v2.8.2_Linux_x64.tar.gz` |

Users need only the corresponding native download. On macOS, open the DMG and drag the app to Applications. On Linux, extract the tar.gz and run the native executable; a graphical desktop and a compatible glibc-based system (Ubuntu 22.04 or newer baseline) are required. No Python installation or X-Plane file modifications are necessary. For affected users, remove only the old TelemetryBridge_AutoGate_v05.lua from FlyWithLua's active Scripts directory before restarting X-Plane.

## Release checks
Native executable architecture and packaging are checked during the build. The Mac app is ad-hoc signed, not Apple-notarised; Windows is unsigned. Confirm real X-Plane operation before public distribution. Audiovisual gear warning remains supported on Windows and macOS as previously implemented; Linux retains visual indication only. All source remains private; no third-party redistribution or licence is implied.

Settings and optional aircraft profiles are read defensively; malformed or missing JSON falls back to defaults. The original PCM gear-warning WAV is embedded in each native build.

For flight simulation only.
