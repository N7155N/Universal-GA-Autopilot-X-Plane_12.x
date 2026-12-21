"""Native packaging for private GitHub Actions; not part of end-user downloads."""
from __future__ import annotations
import os
import platform
from pathlib import Path
import plistlib
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parent
APP = "Universal GA Autopilot"
STEM = "Universal_GA_Autopilot"
VERSION = "2.8"
SOURCE = ROOT / "Universal_GA_Autopilot.py"
WAV = ROOT / "GA_GearWarning.wav"
OUT = ROOT / "release"

def run(*args, cwd=None):
    cmd = [str(a) for a in args]
    print("+", " ".join(cmd), flush=True)
    subprocess.run(cmd, cwd=cwd, check=True)

def check_app(app):
    with (app/"Contents/Info.plist").open("rb") as f:
        info = plistlib.load(f)
    assert info["CFBundleIdentifier"] == "org.universalga.autopilot"
    exe = app/"Contents/MacOS"/info["CFBundleExecutable"]
    assert exe.is_file() and list((app/"Contents").rglob(WAV.name))
    run("/usr/bin/lipo", "-verify_arch", "arm64", exe)
    run("/usr/bin/codesign", "--verify", "--deep", "--strict", app)

def package_mac(app, work, output):
    check_app(app)
    stage = work/"stage"
    stage.mkdir()
    run("/usr/bin/ditto", app, stage/app.name)
    (stage/"Applications").symlink_to("/Applications", target_is_directory=True)
    image = work/output.name
    run("/usr/bin/hdiutil", "create", "-volname", APP, "-fs", "HFS+",
        "-format", "UDZO", "-srcfolder", stage, "-o", image)
    run("/usr/bin/hdiutil", "verify", image)
    mount = work/"mount"
    mount.mkdir()
    run("/usr/bin/hdiutil", "attach", "-readonly", "-nobrowse", "-mountpoint", mount, image)
    try:
        check_app(mount/app.name)
        assert os.readlink(mount/"Applications") == "/Applications"
        assert {p.name for p in mount.iterdir() if not p.name.startswith(".")} == {app.name, "Applications"}
    finally:
        run("/usr/bin/hdiutil", "detach", mount)
    shutil.copyfile(image, output)

def verify_windows(exe):
    with exe.open("rb") as f:
        header=f.read(64)
        assert header[:2] == b"MZ"
        f.seek(struct.unpack_from("<I",header,60)[0])
        pe=f.read(24)
        assert pe[:4] == b"PE\0\0" and struct.unpack_from("<H",pe,4)[0] == 0x8664
        optional=f.read(70)
        assert struct.unpack_from("<H",optional,68)[0] == 2, "Expected GUI executable"

def verify_linux(exe):
    with exe.open("rb") as f:
        head=f.read(64)
    assert head[:4]==b"\x7fELF" and head[4]==2 and head[5]==1 and struct.unpack_from("<H",head,18)[0]==62

def main():
    import tkinter
    print("Tk version:", tkinter.TkVersion, flush=True)
    osname=platform.system()
    arch=platform.machine().lower()
    supported=(osname=="Darwin" and arch in {"arm64","aarch64"}) or (osname in {"Windows","Linux"} and arch in {"x86_64","amd64"})
    if not supported or struct.calcsize("P")!=8:
        raise SystemExit(f"Unsupported native build platform: {osname} {arch}")
    compile(SOURCE.read_bytes(),str(SOURCE),"exec")
    OUT.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="ga_autopilot_") as tmp:
        work=Path(tmp)
        name=APP if osname=="Darwin" else STEM
        args=[sys.executable,"-m","PyInstaller","--noconfirm","--clean","--noupx",
              "--onedir" if osname=="Darwin" else "--onefile","--windowed",
              "--name",name,"--add-data",str(WAV)+":.",
              "--distpath",work/"dist","--workpath",work/"build","--specpath",work]
        if osname=="Darwin":
            args += ["--target-arch","arm64","--osx-bundle-identifier","org.universalga.autopilot"]
        run(*args,SOURCE,cwd=ROOT)
        if osname=="Darwin":
            output=OUT/f"{STEM}_v{VERSION}_AppleSilicon.dmg"
            package_mac(work/"dist"/(APP+".app"),work,output)
        elif osname=="Windows":
            exe=work/"dist"/(STEM+".exe")
            verify_windows(exe)
            output=OUT/f"{STEM}_v{VERSION}_Windows_x64.exe"
            shutil.copyfile(exe,output)
        else:
            exe=work/"dist"/STEM
            verify_linux(exe)
            exe.chmod(0o755)
            output=OUT/f"{STEM}_v{VERSION}_Linux_x64.tar.gz"
            with tarfile.open(output,"w:gz") as tar:
                tar.add(exe,arcname=STEM)
            with tarfile.open(output,"r:gz") as tar:
                assert tar.getnames()==[STEM] and tar.getmember(STEM).mode&0o111
        assert output.stat().st_size>0
        print("Native artifact:",output,flush=True)

if __name__=="__main__":
    main()
