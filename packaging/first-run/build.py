"""Build the portable first-run download edition. No dependency binaries in assets."""
from pathlib import Path
import hashlib, os, shutil, subprocess as sp, sys, tarfile, zipfile
base = Path(__file__).resolve().parents[2]
src = Path(__file__).resolve().parent
out = base / "portable-out"
out.mkdir()
root = out / "WARPIFLETTE"
app = root / "app"
app.mkdir(parents=True)
for path in sorted(base.glob("warp*.py")):
    compile(path.read_text(encoding="utf-8-sig"), path.name, "exec")
    shutil.copyfile(path, app / path.name)
for name in ("launch.py", "runtime-lock.txt", "FIRST-RUN.txt"):
    shutil.copyfile(src / name, root / name)
shutil.copyfile(base / "LICENSE", root / "LICENSE")
shutil.copyfile(base / "packaging" / "ci_toolchain.py", root / "ci_toolchain.py")
windows = os.name == "nt"
launcher = "Lancer WARPIFLETTE.cmd" if windows else "lancer-warpiflette"
shutil.copyfile(src / launcher, root / launcher)
(root / launcher).chmod(0o755)
name = "WARPIFLETTE-Windows-x64.zip" if windows else "WARPIFLETTE-Linux-x64.tar.gz"
archive = out / name
if windows:
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
        for path in sorted(root.rglob("*")):
            if path.is_file():
                z.write(path, path.relative_to(out))
else:
    with tarfile.open(archive, "w:gz") as t:
        t.add(root, arcname=root.name)
(out / (name + ".sha256")).write_text(hashlib.sha256(archive.read_bytes()).hexdigest()+"  "+name+"\n", encoding="ascii")
test = out / "Unpacked test"
test.mkdir()
if windows:
    with zipfile.ZipFile(archive) as z:
        z.extractall(test)
else:
    with tarfile.open(archive) as t:
        t.extractall(test, filter="data")
root = test / "WARPIFLETTE"
env = dict(os.environ, QT_QPA_PLATFORM="offscreen", QT_MEDIA_BACKEND="ffmpeg")
for name in ("PYTHONPATH", "PYTHONHOME"):
    env.pop(name, None)
command = [str(root / launcher)] if windows else ["sh", str(root / launcher)]
for args in (["--smoke"], ["--test-script", str(base / "test_png_export.py")], ["--test-script", str(base / "test_export_selection.py")], ["--smoke"]):
    sp.run(command + args, cwd=root, env=env, check=True, timeout=420)
