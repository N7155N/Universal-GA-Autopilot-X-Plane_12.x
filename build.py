"""Clean native packaging, not included in the community downloads."""
from __future__ import annotations
from pathlib import Path
import os
import platform
import plistlib
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
import time
import wave

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "Universal_GA_Autopilot.py"
SOUND = ROOT / "GA_GearWarning.wav"
RELEASE = ROOT / "release"
VERSION = "2.9.6"
STEM = "Universal_GA_Autopilot"
MAC_NAME = "Universal GA Autopilot"
BUNDLE_ID = "org.universalga.autopilot"

def run(*args, cwd=None):
    cmd = [str(s) for s in args]
    print("+", " ".join(cmd), flush=True)
    subprocess.run(cmd, cwd=cwd, check=True)

def require(condition, message):
    if not condition:
        raise RuntimeError(message)

def validate_wav(path):
    require(path.is_file(), f"Missing gear-warning WAV: {path}")
    with wave.open(str(path), "rb") as wav:
        require(wav.getcomptype() == "NONE" and wav.getnframes() > 0, "Expected nonempty PCM WAV")
        require(wav.getnchannels() in (1, 2) and wav.getsampwidth() in (1, 2, 3, 4),
                "Unsupported WAV sample format")
        data = wav.readframes(wav.getnframes())
        require(len(data) == wav.getnframes() * wav.getnchannels() * wav.getsampwidth(),
                "Truncated gear-warning WAV")
    print("WAV checked:", path, flush=True)

def stage_inputs(work):
    inputs = work / "inputs"
    inputs.mkdir()
    compile(SOURCE.read_bytes(), str(SOURCE), "exec")
    validate_wav(SOUND)
    run(sys.executable, SOURCE, "--fma-self-test")
    source = inputs / SOURCE.name
    sound = inputs / SOUND.name
    shutil.copyfile(SOURCE, source)
    shutil.copyfile(SOUND, sound)
    validate_wav(sound)
    return inputs, source, sound

def check_app(app):
    with (app / "Contents" / "Info.plist").open("rb") as f:
        info = plistlib.load(f)
    require(info.get("CFBundleIdentifier") == BUNDLE_ID, "Incorrect Mac bundle identifier")
    exe = app / "Contents" / "MacOS" / info["CFBundleExecutable"]
    require(exe.is_file(), "Mac app executable missing")
    sound = app / "Contents" / "Resources" / SOUND.name
    if not sound.is_file():
        candidates = [p for p in (app / "Contents").rglob(SOUND.name) if p.is_file()]
        require(bool(candidates), "Packaged Mac WAV not found")
        sound = candidates[0]
    validate_wav(sound)
    # The Xcode lipo CLI takes the input path before -verify_arch.
    run("/usr/bin/lipo", exe, "-verify_arch", "arm64")
    run("/usr/bin/codesign", "--verify", "--deep", "--strict", app)

def create_dmg(app, work, output):
    check_app(app)
    stage = work / "dmg-stage"
    stage.mkdir()
    run("/usr/bin/ditto", app, stage / app.name)
    check_app(stage / app.name)
    (stage / "Applications").symlink_to("/Applications", target_is_directory=True)
    image = work / output.name
    command = ["/usr/bin/hdiutil", "create", "-volname", MAC_NAME, "-fs", "HFS+",
               "-format", "UDZO", "-srcfolder", str(stage), "-o", str(image)]
    # Some hosted macOS runners transiently report a busy disk image.
    for attempt in range(1, 4):
        print(f"Creating disk image (attempt {attempt}/3)", flush=True)
        result = subprocess.run(command, capture_output=True, text=True)
        print(result.stdout, end="", flush=True)
        print(result.stderr, end="", file=sys.stderr, flush=True)
        if result.returncode == 0:
            break
        if "resource busy" not in (result.stdout + result.stderr).lower() or attempt == 3:
            raise RuntimeError(f"hdiutil create returned {result.returncode}")
        image.unlink(missing_ok=True)
        time.sleep(5 * attempt)
    require(image.is_file() and image.stat().st_size > 0, "Disk image missing")
    run("/usr/bin/hdiutil", "verify", image)
    # Mount the finished image on the real Mac runner and verify its contents.
    mount = work / "dmg-mount"
    mount.mkdir()
    run("/usr/bin/hdiutil", "attach", "-readonly", "-nobrowse", "-mountpoint", mount, image)
    try:
        check_app(mount / app.name)
        require(os.readlink(mount / "Applications") == "/Applications", "Applications link invalid")
    finally:
        run("/usr/bin/hdiutil", "detach", mount)
    shutil.copyfile(image, output)

def verify_windows(exe):
    with exe.open("rb") as f:
        dos = f.read(64)
        require(dos[:2] == b"MZ" and len(dos) == 64, "Windows PE header missing")
        f.seek(struct.unpack_from("<I", dos, 60)[0])
        pe = f.read(24)
        require(pe[:4] == b"PE\0\0" and struct.unpack_from("<H", pe, 4)[0] == 0x8664,
                "Expected x64 Windows executable")
        optional = f.read(70)
        require(struct.unpack_from("<H", optional, 68)[0] == 2, "Expected GUI subsystem")

def verify_linux(exe):
    with exe.open("rb") as f:
        head = f.read(64)
    require(head[:4] == b"\x7fELF" and head[4:6] == b"\x02\x01"
            and struct.unpack_from("<H", head, 18)[0] == 62, "Expected x64 Linux ELF binary")

def main():
    import tkinter
    print("Tk version:", tkinter.TkVersion, flush=True)
    system = platform.system()
    machine = platform.machine().lower()
    native = (system == "Darwin" and machine in {"arm64", "aarch64"}) or (
        system in {"Windows", "Linux"} and machine in {"amd64", "x86_64"})
    require(native and struct.calcsize("P") == 8, f"Unsupported build host: {system} {machine}")
    RELEASE.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="uga_clean_") as folder:
        work = Path(folder)
        inputs, source, sound = stage_inputs(work)
        name = MAC_NAME if system == "Darwin" else STEM

        # Both the spec and its verified source/data files live together.
        # This prevents PyInstaller from resolving the WAV against an empty
        # temporary spec directory. The explicit absolute path is deliberate.
        args = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
                "--noupx", "--onedir" if system == "Darwin" else "--onefile",
                "--windowed", "--name", name, "--add-data", str(sound) + ":.",
                "--distpath", work / "dist", "--workpath", work / "build",
                "--specpath", inputs]
        if system == "Darwin":
            args += ["--target-arch", "arm64", "--osx-bundle-identifier", BUNDLE_ID]
        run(*args, source, cwd=inputs)

        if system == "Darwin":
            output = RELEASE / f"{STEM}_v{VERSION}_AppleSilicon.dmg"
            app = work / "dist" / (MAC_NAME + ".app")
            check_app(app)
            smoke = work / "native-smoke"
            smoke.mkdir()
            try:
                subprocess.run([str(app / "Contents" / "MacOS" / MAC_NAME),
                                "--native-smoke-test", str(smoke)], check=True, timeout=40)
                require((smoke / "smoke-passed").is_file(), "Native GUI smoke check did not complete")
            finally:
                log = smoke / "smoke.log"
                if log.is_file():
                    print(log.read_text(encoding="utf-8"), flush=True)
            create_dmg(app, work, output)
        elif system == "Windows":
            exe = work / "dist" / (STEM + ".exe")
            verify_windows(exe)
            output = RELEASE / f"{STEM}_v{VERSION}_Windows_x64.exe"
            shutil.copyfile(exe, output)
        else:
            exe = work / "dist" / STEM
            verify_linux(exe)
            exe.chmod(0o755)
            output = RELEASE / f"{STEM}_v{VERSION}_Linux_x64.tar.gz"
            with tarfile.open(output, "w:gz") as tar:
                tar.add(exe, arcname=STEM)
            with tarfile.open(output, "r:gz") as tar:
                require(tar.getnames() == [STEM] and tar.getmember(STEM).mode & 0o111,
                        "Linux archive or executable permissions invalid")
        require(output.is_file() and output.stat().st_size > 0, "Release file missing")
        print("Clean native download:", output, flush=True)

if __name__ == "__main__":
    main()
