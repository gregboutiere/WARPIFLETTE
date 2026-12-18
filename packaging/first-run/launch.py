from pathlib import Path
import os, shutil, subprocess as sp, sys, tempfile
sys.path.insert(0, str(Path(__file__).resolve().parent))
from ci_toolchain import BUILD, PACKS, download, unpack_ff

root = Path(__file__).resolve().parent
cache = root / ".runtime"
target = "windows-x64" if os.name == "nt" else "linux-x64"
suffix = ".exe" if os.name == "nt" else ""
ready = cache / "ready-v1"
if not ready.is_file():
    print("First run: fetching pinned dependencies. No administrator rights needed.", flush=True)
    with tempfile.TemporaryDirectory(prefix="setup-", dir=cache) as tmp:
        tmp = Path(tmp)
        stage = tmp / "payload"
        (stage / "bin").mkdir(parents=True)
        flavor, ext, digest = PACKS[target]
        name = f"ffmpeg-n8.1.4-42-g989534991c-{flavor}-gpl-8.1.{ext}"
        download(BUILD + name, tmp / name, digest, [])
        unpack_ff(tmp / name, stage, suffix)
        for tool in ("ffmpeg", "ffprobe"):
            (stage / "bin" / (tool + suffix)).chmod(0o755)
            sp.run([stage / "bin" / (tool + suffix), "-version"], check=True, stdout=sp.DEVNULL, timeout=30)
        sp.run([sys.executable, "-I", "-m", "pip", "--isolated", "install", "--no-cache-dir",
                "--disable-pip-version-check", "--index-url", "https://pypi.org/simple",
                "--only-binary=:all:", "--no-deps", "--require-hashes", "--target", str(stage / "packages"),
                "-r", str(root / "runtime-lock.txt")], check=True)
        for name in ("bin", "packages", "LICENSE.txt"):
            dest = cache / name
            if dest.exists():
                raise RuntimeError(f"Incomplete setup. Rename the .runtime folder and try again: {dest}")
            (stage / name).rename(dest)
        ready.touch(exist_ok=False)
os.environ["PATH"] = str(cache / "bin") + os.pathsep + os.environ.get("PATH", "")
sys.path[:0] = [str(root / "app"), str(cache / "packages")]
if len(sys.argv) > 2 and sys.argv[1] == "--test-script":
    import runpy
    script = sys.argv[2]
    sys.path.append(str(Path(script).resolve().parent))
    sys.argv = sys.argv[2:]
    runpy.run_path(script, run_name="__main__")
else:
    from warp_core import ff
    from warpiflette import main
    for tool in ("ffmpeg", "ffprobe"):
        if Path(ff(tool)).resolve().parent != (cache / "bin").resolve():
            raise RuntimeError(f"Portable tool unavailable: {tool}")
    raise SystemExit(main())
