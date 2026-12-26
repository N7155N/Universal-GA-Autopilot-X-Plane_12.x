# Universal GA Autopilot v2.9.6 — private release project

A standalone desktop autopilot panel for X-Plane 12, using the native localhost UDP interface on port 49000. No FlyWithLua or telemetry bridge is required.

## V2.9.6 — Stability and approach monitoring

- VS now shows ACT (pilot indicated FPM) and SEL (native selected FPM), independently. CRS adds signed native glideslope deviation in dots, selected from the active AP's NAV1/NAV2 receiver and pilot/copilot side. Invalid, stale, GPS or backcourse guidance displays dashes; this readout never generates control commands.
- A sustained, confirmed loss of active vertical mode with AP engaged is highlighted in red, including ALT LOST / GS ARMED during approach. A 0.6-second guard suppresses short mode handovers; unknown/conflicting telemetry does not imply loss. A confirmed single-axis AP with no previous vertical mode receives a lateral-only advisory rather than a false red alarm.
- Rotating local application log records stable FMA transitions, native state, AP type/single-axis/override, altitude and VSI actual/selected, approach signals/deviation, deliberate panel mode/CDI commands and altitude/VS dial requests. These diagnostics are local; no extra plugin or upload.
- Native AP capture and servo logic remain untouched. No automatic ALT re-engage, forced GS capture or disconnect. The earlier Warrior II simulator test showed loss of ALT before GS capture; manual ALT re-engagement was followed by native LOC/GS tracking. The root cause needs a repeat live approach with the new log.

## V2.9.5 — Native approach monitoring & flight mode annunciation

- Independent lateral/vertical active and armed modes across the top FMA strip, with AP/FD and approach readback. Green denotes native active, amber denotes armed/partial or caution; unknown is marked rather than fabricated. APPR capture indication requires both native lateral and vertical capture.
- Distinguishes VOR, LOC, GPS, GPSS, BC, GS and GP using the native selected AP-side navigation source, radio channel, and optional simulator guidance telemetry. The pilot CDI control remains pilot-side; a differing copilot AP source is shown separately. Integrated/aircraft-specific modes are identified conservatively; unknown sources stay generic.
- Independent horizontal and vertical radio signal monitoring; captured-mode signal loss is red. GPS vertical availability may not confirm barometric VNAV, so GP uncertainty is shown without declaring a false ILS loss. Native mode enum versus autopilot-state bit conflicts show MODE CHECK. No capture override, forced autopilot mode or automatic disconnect.
- NAV, APPR and B/C requests wait through a CDI source-change acknowledgement. A failed change shows CDI NOT CONFIRMED; click CDI again to retry. Heading, altitude and autopilot disengagement controls remain available. The FMA and original gear-warning audio are read-only except for deliberate pilot button commands.
- Internal build checks exercise synthetic ILS capture progression, source selection, lost signals, GP/BC and conflicts on all three platforms. Native Mac GUI tests also exercise the actual button/UDP path. Actual X-Plane flights, including aircraft-specific autopilots, still require cockpit verification.

## V2.9.4 — Northern Lights edition

A small tribute to Stan (northernlites), whose feedback helped improve the community instrument. The tiny engraved NL on the bezel toggles subtle aurora-green night illumination. The standard appearance is unchanged apart from the engraving; users may return to it at any time. The selected appearance is remembered in the existing local settings file. A brief decorative startup message reads NORTHERNLITES — TEST PILOT APPROVED, also shown when enabling night mode. This is a playful acknowledgment, not an operational annunciator or certification. No autopilot commands are sent by the theme toggle, and active/armed AP indications and gear warnings retain their original colours.

## V2.9.3 — course and CDI control

- CRS between HDG and ALT: displays the confirmed selected NAV1/NAV2 OBS radial, or the GPS course (DTK/OBS).
- Wheel or left/right click adjusts the selected OBS 1°; Shift increases the step to 10°. GPS is adjustable only in native OBS mode; in normal GPS navigation DTK is read-only. No flight-plan or GPS override is used.
- Middle-click CRS, or left-click the dedicated bottom-left CDI button, cycles NAV1 → NAV2 → GPS → NAV1. Source indication changes only on simulator acknowledgement; controls wait for the pending change. A Mac trackpad may use Shift+right-click on CRS or the CDI button.
- CLIMB and DSC request X-Plane's native climb/descent modes; aircraft-specific mode support varies.
- Mac: correctly map physical middle/right clicks, use a menu-bar-free accessory application in floating mode to mitigate unexpected application menu activation (no Dock icon in accessory mode; reopen via Applications). The v2.9.2 native floating-window fallback remains. Real X-Plane menu behavior still needs live confirmation.
- All platforms: mouse wheel handled on the instrument canvas only, no global mouse-wheel binding. New navigation datarefs are optional, with stale-data guards.

## V2.9.1 — navigation and local weather readouts
Adds separate NAV1 and NAV2 DME distances and the active pilot-side GPS waypoint/direct-to distance in nautical miles. The GPS field is not distance to the final waypoint of a multi-leg flight plan. A confirmed absent signal/target reads 0.0 in grey; unknown or stale data reads ---.
The cyan AREA QNH indicates X-Plane's local weather QNH in hPa, not the orange pilot-selected altimeter setting. It is read-only and does not automatically adjust the aircraft. All four additions use optional native UDP datarefs and cannot block the existing autopilot connection when unsupported. No Lua or other plugin is required. The compact layout's dimensions and existing controls are unchanged.

## V2.9.0 — scalable instrument face
Dark metal bezel, raised 3D keys, recessed readouts, colour-coded active/armed modes and five rotary-style controls. The title-bar-free window starts as a compact horizontal strip and automatically changes to a taller layout when resized. Drag a blank part of the bezel (for example, beside the connection status) to move the window. Drag any edge or corner to resize. Click the small **X** in the top-right corner to close; reopen by launching the app again. Window size and position are saved on close. The first launch of this design uses the new compact default instead of the old title-bar geometry.

Use the wheel over a dial to change it, Shift+wheel for coarse adjustment, left-click the dial knob to increase and right-click to decrease. BARO uses either mouse button across its card; middle-click for standard pressure (Mac: Shift+right-click). Click the GEAR WARNING label for the existing horn test. The autopilot is still standalone, using the native UDP interface. Its controls, gear alert, audio and aircraft profiles are retained. On macOS the app now configures a native floating window across Spaces and full-screen workspaces without stealing focus. If native setup is unavailable it falls back to a normal floating window. Exclusive full-screen capture may still require windowed/borderless-windowed simulator mode.

## Build
Go to **Actions → Build Universal GA Autopilot → Run workflow**. Select all or just one platform. Three native jobs build independently; downloading an artifact yields only the release file inside GitHub's ZIP. Builds also run when a version tag starting with `v` is pushed or a commit on main explicitly includes `[build release]`. Ordinary commits skip all build jobs and consume no build-runner minutes. Artifacts expire after 14 days; download promptly.

| Platform | Release file |
|---|---|
| Windows x64 | `Universal_GA_Autopilot_v2.9.6_Windows_x64.exe` |
| Apple Silicon Mac | `Universal_GA_Autopilot_v2.9.6_AppleSilicon.dmg` |
| Linux x64 | `Universal_GA_Autopilot_v2.9.6_Linux_x64.tar.gz` |

Users need only the corresponding native download. On macOS, open the DMG and drag the app to Applications. On Linux, extract the tar.gz and run the native executable; a graphical desktop and a compatible glibc-based system (Ubuntu 22.04 or newer baseline) are required. No Python installation or X-Plane file modifications are necessary. For affected users, remove only the old TelemetryBridge_AutoGate_v05.lua from FlyWithLua's active Scripts directory before restarting X-Plane.

## Release checks
## Stability update v2.9.2

- All platforms: retry failed telemetry and rendering callbacks, disable controls on stale data even if the display stops updating, and recover saved off-screen positions.
- Mac only: native floating window properties, no hide-on-deactivation and full-screen workspace support. If necessary, the app automatically falls back to a normal window.
- Internal error log: `~/Library/Logs/Universal_GA_Autopilot.log` on macOS; `~/.universal_ga_autopilot.log` on Windows/Linux. It rotates at 128 KB. No additional user installation.
- Existing 3D appearance, QNH, DME/GPS distances, UDP controls and gear-warning WAV retained.

Native executable architecture and packaging are checked during the build. The Mac app is ad-hoc signed, not Apple-notarised; Windows is unsigned. Confirm real X-Plane operation before public distribution. Audiovisual gear warning remains supported on Windows and macOS as previously implemented; Linux retains visual indication only. All source remains private; no third-party redistribution or licence is implied.

Settings and optional aircraft profiles are read defensively; malformed or missing JSON falls back to defaults. The original PCM gear-warning WAV is embedded in each native build.

For flight simulation only.
