# Universal GA Autopilot v3.1.6 — release project

A standalone desktop autopilot panel for X-Plane 12, using native UDP (localhost port 49000 by default; configurable for a trusted local network). No FlyWithLua or telemetry bridge is required.

## V3.1.6 — Exact heading and altitude selector correction

- HDG (1°/5°) and ALT (100/1000 ft) now send one absolute native selector target per deliberate gesture instead of a burst of identical increment commands. No AP mode, servo or override writes. Other selectors retain existing native commands.
- Canvas-local wheel coordinates, wider outer-ring hit tolerance, right-button state support and visible FINE/COARSE hints. Actual selected values remain simulator readback; if the target is not acknowledged the dial shows NOT CONFIRMED. Custom aircraft may reject native selector writes.
- The regression check verifies exact target payloads, heading wraparound, rapid consecutive adjustments, right release, ignored writes and single-axis interlocks. Live simulator verification remains required.

## V3.1.5 — Enhanced rotary controls

- Concentric instrument knobs: inner cap for fine increments; outer knurled ring for coarse increments. Scroll directly over either ring, or hold the right mouse button while scrolling anywhere over a dial for coarse adjustment. Shift-wheel remains available.
- Nominal fine/coarse increments: HDG and CRS 1°/5°, ALT 100/1000 ft, VS 100/500 fpm, IAS 1/5 kt, BARO 1/10 hPa. Native commands retain the aircraft's configured step size; actual selected values follow simulator readback. Mach mode uses native Mach increments.
- Left/right clicks increment/decrement; right-click decrement occurs on release only if no wheel gesture was used. Middle-click CDI, standard BARO and IAS/Mach shortcuts retained. On Mac Shift-right-click shortcuts remain available when not scrolling.
- Wheel events handled locally on the instrument; no global mouse-wheel hook. Native AP control and profile safeguards unchanged.

## V3.1.4 — Aircraft identification fallback

- Valid UDP telemetry no longer requires an ICAO identifier. A verified aircraft UI name is used when ICAO is absent.
- With neither identifier, basic native GA commands and manual profile selection remain available while telemetry is fresh. Anonymous choices are temporary, not saved to disk; advanced functions remain restricted. Confirmed single-axis restrictions and command readback are unchanged.
- Aircraft name fallback does not install servos or guarantee that an aircraft accepts native AP commands. No Lua required.

## V3.1.3 — Simplified universal architecture

- One fixed 20-key layout, AUTO plus Classic GA, Modern GA and Airliner profiles, and optional Custom capability selection. Previous aircraft-specific preferences migrate to the corresponding generic profile.
- Permanent VS, ALT, CAPT ALT, UP/DN, YD, TO/GA, FLC, VNAV, LNAV, B/C, reduced bank and A/T controls. Unsupported controls are dimmed. Separate legacy CLIMB/DSC buttons are replaced by FLC, VS, UP/DN and TO/GA.
- TO/GA sends only native take_off_go_around; mode and AP/FD results are simulator readback. No synthetic thrust, automatic re-engagement or forced GS capture. Native YD is separately requested; AUTO uses conservative capability hints (not a guarantee of equipment); Custom can request additional verified controls.
- Middle-click IAS to switch native knots/Mach on identified compatible native TBM or airliner types; selected Mach is shown from native readback, and the speed dial uses native increments. Mac trackpad Shift-right-click also switches. Actual IAS stays in knots.
- Native GA geometric VNAV and airliner FMS VNAV share one position. A/T and airliner FMS VNAV retain the existing conservative compatible Boeing/Airbus identity, native AP type, fresh readback and override guard. Add-on aircraft can ignore native commands; verify cockpit feedback. No Lua needed.

## V3.1.2 — Consistent vertical controls

- ALT hold, VS, CAPT ALT (native altitude-arm request) and both altitude/VS encoders are standard for pitch-capable profiles, including AUTO and CUSTOM. CAPT ALT is amber only on confirmed native arming; native ALT hold is indicated independently.
- Aircraft-specific controls remain separate; nose-up/down retain their native pitch functions. Confirmed single-axis aircraft block vertical controls; unknown pitch capability does not enable them. Native requests do not guarantee that an add-on implements altitude preselection. No synthetic capture or automatic vertical mode changes.
- Custom profiles now reserve four slots for AP ENG and core vertical controls; older overfull layouts retain the first 12 optional controls in panel order.

## V3.1.1 — Altitude encoder hotfix

- Restores ALT encoder for confirmed pitch-capable AP profiles with ALT hold even without ALT SEL, including generic and classic Baron configurations.
- The encoder sends native altitude up/down commands; selected altitude updates only from simulator readback. ALT SEL availability, native capture behavior and single-axis safeguards remain unchanged. Setting the native target does not install altitude preselection; aircraft capability determines response.

## V3.1.0 — Aircraft-family control layouts

- Diamond DA40/42/62/50 with native GFC 700: FLC (native pitch speed mode), VNV (native geometric descent), altitude preselection, manual power. No autothrottle.
- Saab 340 (SF34): IAS, CLIMB, ALTS and yaw damper where supported by native AP. No autothrottle. Legacy/custom variants may require manual selection.
- Baron BE55/56/58: classic ALT, HDG, NAV, APPR, BC, pitch rocker and yaw damper when configured. GFC 700 retrofit follows Modern GA instead. No autothrottle.
- Boeing 737-family and other recognised Boeing transports: HDG SEL, VOR LOC, APP, LVL CHG, native GPSS LNAV, FMS VNAV, A/T ARM, SPEED and A/T OFF.
- Airbus A320/A330-family and recognised Airbus transports: NAV (FMS), LOC, APPR, OP CLB/DES (native level-change equivalent), FMS VNAV, A/THR ARM/SPD/OFF. These are native X-Plane equivalents, not a replica of Airbus FCU push/pull, dual AP or full FMGS/FADEC custom logic.
- Advanced airliner functions require matching family, native airliner AP type, no autopilot override and valid fresh status. The native arm flag alone is not evidence of installed equipment. No virtual throttle or custom pitch controller; FLC/LVL CHG requests native level_change. Airliner VNAV requests FMS; GA VNV requests vnav. Explicit A/T ARM precedes SPEED, A/T OFF hard-disarms. Native A/T readback indicates OFF/ARM/SPD/REF/IDLE or unknown.
- Unknown/custom plug-in aircraft retain a conservative fallback; family layouts are not evidence of actual add-on support. IAS adjustments are disabled when the native speed selector is in Mach mode (or airliner units unknown), with indicated knot-equivalent readback retained. Native ILS capture and existing diagnostics are preserved.
- Manual layouts and CUSTOM selection remain available (up to 15 controls plus AP ENG). Advanced thrust controls remain guarded; manual profile cannot override incompatible native evidence.
- References: Laminar X-Plane Developer articles on preconfigured autopilots, autopilot VNAV, LNAV/GPSS and autothrottle; Laminar 737/A330/Baron operating manuals; Garmin DA62 G1000 NXi guide; Saab 340 AFS documented mode list. Aircraft-specific add-ons require in-simulator validation; custom plugin adapters may be needed.

## V3.0.0 — Adaptive Autopilot Architecture

- AUTO reads the configured Plane Maker autopilot type and single-axis flag using native UDP. The detected type selects a Classic GA, Modern GA, Transport or conservative Generic control policy; no aircraft files are modified.
- Click the profile indicator at the top left to open Profile & UDP settings. Choose AUTO, CLASSIC GA, MODERN GA, TRANSPORT or CUSTOM. Manual choices are remembered by ICAO, native AP type and optionally the first 48 bytes of the aircraft UI name when the simulator supplies them. CUSTOM enables an explicit selection of existing controls. AUTO restores recognition. If two variants supply indistinguishable identity telemetry, they share a preference.
- Disabled keys are dimmed and their commands blocked at dispatch; actual native armed/active annunciation remains visible. Native single-axis identification always inhibits vertical mode and dial commands. Generic AUTO is conservative; the pilot may manually select a layout for a verified custom add-on. Manual layouts are preferences, not proof of aircraft-specific command support.
- Set the simulator's trusted local IPv4 address and UDP port in the same dialog. Default localhost:49000. Remote mode uses a new local socket, discards old telemetry and accepts packets only from the configured host. Native UDP is unauthenticated; do not expose the port to the internet. Close/Apply saves the existing window and preferences without requiring any extra files from the user.
- The v2.9.6 monitoring and native ILS capture logic are unchanged. FLC/FLCH expansion, autothrottle, VNAV, optional Lua and web clients remain later Series 3 milestones.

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

Use the wheel over the inner knob for fine adjustment and outer ring for coarse adjustment, or hold right click or Shift while scrolling. Left-click the dial knob to increase and right-click (release without scrolling) to decrease. BARO uses either mouse button across its card; middle-click for standard pressure (Mac: Shift+right-click). Click the GEAR WARNING label for the existing horn test. The autopilot is still standalone, using the native UDP interface. Its controls, gear alert, audio and aircraft profiles are retained. On macOS the app now configures a native floating window across Spaces and full-screen workspaces without stealing focus. If native setup is unavailable it falls back to a normal floating window. Exclusive full-screen capture may still require windowed/borderless-windowed simulator mode.

## Build
Go to **Actions → Build Universal GA Autopilot → Run workflow**. Select all or just one platform. Three native jobs build independently; downloading an artifact yields only the release file inside GitHub's ZIP. Builds also run when a version tag starting with `v` is pushed or a commit on main explicitly includes `[build release]`. Ordinary commits skip all build jobs and consume no build-runner minutes. Artifacts expire after 14 days; download promptly.

| Platform | Release file |
|---|---|
| Windows x64 | `Universal_GA_Autopilot_v3.1.6_Windows_x64.exe` |
| Apple Silicon Mac | `Universal_GA_Autopilot_v3.1.6_AppleSilicon.dmg` |
| Linux x64 | `Universal_GA_Autopilot_v3.1.6_Linux_x64.tar.gz` |

Users need only the corresponding native download. On macOS, open the DMG and drag the app to Applications. On Linux, extract the tar.gz and run the native executable; a graphical desktop and a compatible glibc-based system (Ubuntu 22.04 or newer baseline) are required. No Python installation or X-Plane file modifications are necessary. For affected users, remove only the old TelemetryBridge_AutoGate_v05.lua from FlyWithLua's active Scripts directory before restarting X-Plane.

## Release checks
## Stability update v2.9.2

- All platforms: retry failed telemetry and rendering callbacks, disable controls on stale data even if the display stops updating, and recover saved off-screen positions.
- Mac only: native floating window properties, no hide-on-deactivation and full-screen workspace support. If necessary, the app automatically falls back to a normal window.
- Internal error log: `~/Library/Logs/Universal_GA_Autopilot.log` on macOS; `~/.universal_ga_autopilot.log` on Windows/Linux. It rotates at 128 KB. No additional user installation.
- Existing 3D appearance, QNH, DME/GPS distances, UDP controls and gear-warning WAV retained.

Native executable architecture and packaging are checked during the build. The Mac app is ad-hoc signed, not Apple-notarised; Windows is unsigned. Confirm real X-Plane operation before public distribution. Audiovisual gear warning remains supported on Windows and macOS as previously implemented; Linux retains visual indication only. The project’s original source code and documentation are available under the [MIT License](LICENSE). Third-party materials and dependencies remain subject to their own licences.

Settings and optional aircraft profiles are read defensively; malformed or missing JSON falls back to defaults. The original PCM gear-warning WAV is embedded in each native build.

For flight simulation only.
