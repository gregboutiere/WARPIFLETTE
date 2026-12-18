#!/usr/bin/env python3
"""Build a relocatable WARPIFLETTE kit from native, explicitly supplied tools."""
import argparse
import csv
import json
from importlib import metadata
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile
import hashlib

PROJECT = Path(__file__).resolve().parents[1]
WINDOWS = os.name == 'nt'
MAC = sys.platform == 'darwin'
ARCH = {'amd64':'x64','x86_64':'x64','arm64':'arm64','aarch64':'arm64'}.get(platform.machine().lower())
PLATFORM = f'macos-{ARCH}' if MAC else 'windows-x64' if WINDOWS else 'fedora-x64'
PACKAGES = ('PySide6', 'PySide6_Essentials', 'PySide6_Addons', 'shiboken6',
            'numpy', 'opencv-python-headless')
PAIRS = {'pyside6_essentials': 'pyside6', 'pyside6_addons': 'pyside6', 'shiboken6': 'pyside6'}
SMOKE = """\
from pathlib import Path
import sys
import os

here = Path(__file__).resolve().parent
os.environ['PATH'] = str(here / 'bin') + os.pathsep + os.environ.get('PATH', '')
sys.path[:0] = [str(here / 'app'), str(here / 'packages')]
from warpiflette import main
from warp_core import ff

for name in ('ffmpeg', 'ffprobe'):
    assert Path(ff(name)).resolve().parent == (here / 'bin').resolve(), name
if '--check-bundle' in sys.argv:
    sys.argv[sys.argv.index('--check-bundle')] = '--smoke'
    from PySide6 import QtCore, QtGui, QtMultimedia, QtWidgets
    import cv2, numpy
    for module in (QtCore, QtGui, QtMultimedia, QtWidgets, cv2, numpy):
        assert Path(module.__file__).resolve().is_relative_to(here / 'packages'), module
raise SystemExit(main())
"""
WIN_LAUNCH = r"""@echo off
setlocal
set "ROOT=%~dp0"
"%ROOT%python\python.exe" -I -B "%ROOT%launch.py" %*
exit /b %errorlevel%
"""
LIN_LAUNCH = """#!/usr/bin/env sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
exec "$root/python/bin/python3" -I -B "$root/launch.py" "$@"
"""

def run(*args, **kw):
    return subprocess.run([str(x) for x in args], check=True, **kw)

def resolved(path):
    return Path(path).expanduser().resolve(strict=True)

def version_key(name):
    return re.sub(r'[-_.]+', '_', name.lower())

def package_versions():
    out = {}
    for line in (PROJECT / 'requirements.txt').read_text(encoding='utf-8').splitlines():
        if line.strip() and not line.startswith('#'):
            name, version = line.split('==', 1)
            out[version_key(name.strip())] = version.strip()
    return out

# No Qt WebEngine/Charts/Graphs/PDF or QML UI ships in WARPIFLETTE.
# Keep the multimedia backend, platform plugins and their shared dependencies.
UNUSED_QT = re.compile(
    r"qt(?:6)?(?:webengine|webchannel|websockets|webview|charts|graphs|pdf|"
    r"quick3d|quicktimeline|datavisualization|location|positioning|scxml|"
    r"remoteobjects|serialbus|serialport|bluetooth|nfc|sensors|texttospeech|"
    r"httpserver|grpc|protobuf|spatialaudio|virtualkeyboard|3d|networkauth|statemachine|"
    r"designer|help|uitools|labs|quickcontrols|quickdialogs|quicklayouts|quickparticles|"
    r"quickshapes|quicktemplates|quicktest|quickvectorimage|multimediaquick|multimediawidgets)"
    r"|webengineprocess|qtwebengine|qtpdf|qpdfplugin|qpdf(?:\.so|\.dll)|virtualkeyboard",
    re.I,
)


def copy_qt_file(path):
    parts = path.parts
    if parts[0].casefold() != "pyside6":
        return True
    lower = {part.lower() for part in parts[1:]}
    if lower & {"qml", "typesystems", "include", "metatypes", "examples", "glue"}:
        return False
    if any(UNUSED_QT.search(part) for part in parts[1:]):
        return False
    return True


def copy_packages(dest, sites):
    search = tuple(str(resolved(p)) for p in sites) if sites else tuple(sys.path)
    all_dists = list(metadata.distributions(path=search))
    pins = package_versions()
    inventory = {}
    for name in PACKAGES:
        key = version_key(name)
        version = pins[PAIRS.get(key, key)]
        d = next((d for d in all_dists if d.metadata['Name'] and
                  version_key(d.metadata['Name']) == key and d.version == version), None)
        if not d or not d.files:
            raise SystemExit(f'Dépendance exacte introuvable : {name}=={version}.')
        retained = set()
        skipped = 0
        records = []
        for f in d.files:
            if key.startswith("pyside6") and not copy_qt_file(f):
                skipped += 1
                continue
            if '..' in f.parts or '__pycache__' in f.parts or f.suffix == '.pyc':
                continue
            retained.add(f.as_posix())
            if f.name == "RECORD" and f.parts[0].endswith(".dist-info"):
                records.append(f)
                continue
            p = Path(d.locate_file(f))
            if not p.is_file():
                raise SystemExit(f'Installation incomplète : {name}, {f}')
            dst = dest / f
            dst.parent.mkdir(parents=True, exist_ok=True)
            if dst.exists():
                if p.read_bytes() != dst.read_bytes():
                    raise SystemExit(f'Dépendances en conflit : {f}')
            else:
                shutil.copy2(p, dst)
        for f in records:
            original = Path(d.locate_file(f))
            with original.open(encoding="utf-8", newline="") as source:
                rows = [row for row in csv.reader(source) if row and row[0] in retained]
            dst = dest / f
            dst.parent.mkdir(parents=True, exist_ok=True)
            with dst.open("w", encoding="utf-8", newline="") as file:
                csv.writer(file).writerows(rows)
        inventory[name] = {
            "version": version,
            "excluded_unused_files": skipped,
            "native_components": sorted(x for x in retained if re.search(
                r"\.(?:dll|dylib|pyd|so(?:\.\d+)*)$|\.framework/", x, re.I
            )),
        }
        print(f'{name}=={version}; excluded unused files: {skipped}', flush=True)
    return inventory

def copy_runtime(root, dest):
    if WINDOWS:
        # Official CPython installation: stdlib only, never its user/site packages.
        shutil.copytree(root / 'DLLs', dest / 'DLLs', ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
        shutil.copytree(root / 'Lib', dest / 'Lib', ignore=shutil.ignore_patterns('site-packages', '__pycache__', '*.pyc', 'test', 'tests', 'ensurepip'))
        for p in root.iterdir():
            if p.is_file() and (p.suffix.lower() == '.dll' or p.name in ('python.exe', 'LICENSE.txt')):
                shutil.copy2(p, dest / p.name)
        return dest / 'python.exe'
    # Trust only symlinks within a supplied relocatable runtime (not a system /usr).
    for child in root.rglob('*'):
        if child.is_symlink() and (os.path.isabs(os.readlink(child)) or
                not child.resolve(strict=True).is_relative_to(root)):
            raise SystemExit(f'Lien hors du runtime autonome : {child.relative_to(root)}')
    shutil.copytree(root, dest, symlinks=True,
                    ignore=shutil.ignore_patterns('site-packages', '__pycache__', '*.pyc'))
    return dest / 'bin' / 'python3'

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--runtime', type=Path, default=Path(sys.base_prefix) if WINDOWS else None,
                        required=not WINDOWS, help='CPython officiel Windows ou runtime CPython Linux autonome')
    parser.add_argument('--site', type=Path, action='append', default=[],
                        help='Dossiers contenant les roues installées (lire README)')
    parser.add_argument('--ffmpeg-bin', type=Path, required=True, help='Répertoire contenant FFmpeg et FFprobe')
    parser.add_argument('--ffmpeg-license', type=Path, required=True, help='Licence de ce build FFmpeg')
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--label', default='recette', help='Identifiant explicite du paquet ; défaut : recette')
    args = parser.parse_args()
    if sys.version_info[:2] < (3, 10) or ARCH is None or (not MAC and ARCH != 'x64'):
        raise SystemExit('Python 3.10+ natif : x64, ou macOS arm64.')
    if not (WINDOWS or MAC or sys.platform.startswith('linux')):
        raise SystemExit('Build natif Windows, Linux ou macOS uniquement.')
    if MAC and ARCH == 'x64':
        translated = subprocess.run(['/usr/sbin/sysctl','-in','sysctl.proc_translated'],
                                    capture_output=True,text=True).stdout.strip()
        if translated == '1':
            raise SystemExit('Rosetta détectée : utiliser le Python arm64 natif de ce Mac.')
    if not re.fullmatch(r'[A-Za-z0-9._-]{1,48}', args.label):
        raise SystemExit('Identifiant de paquet incorrect.')
    args.output_dir.mkdir(parents=True, exist_ok=True)
    out = args.output_dir.resolve()
    name = f'WARPIFLETTE-{args.label}-{PLATFORM}'
    ext = '.zip' if WINDOWS else '.tar.gz'
    delivery = out / (name + ext)
    sumfile = delivery.with_suffix(delivery.suffix + '.sha256')
    if delivery.exists() or sumfile.exists():
        raise SystemExit('Le paquet existe déjà : changer --label ou de dossier.')
    suffix = '.exe' if WINDOWS else ''
    avsrc = resolved(args.ffmpeg_bin)
    ffmpeg = resolved(avsrc / f'ffmpeg{suffix}')
    ffprobe = resolved(avsrc / f'ffprobe{suffix}')
    if MAC:
        required_arch = 'arm64' if ARCH == 'arm64' else 'x86_64'
        for exe in (ffmpeg, ffprobe):
            archs=run('/usr/bin/lipo','-archs',exe,capture_output=True,text=True).stdout.split()
            if required_arch not in archs:
                raise SystemExit(f'Architecture native absente : {exe.name}')
            # Do not silently package Homebrew-linked executables that only run on this Mac.
            deps=run('/usr/bin/otool','-L',exe,capture_output=True,text=True).stdout
            for line in deps.splitlines():
                if line[:1].isspace() and not line.strip().startswith(('/usr/lib/','/System/Library/')):
                    raise SystemExit(f'Bibliothèque externe dans {exe.name} : {line.strip()}')
    encoders = run(ffmpeg, '-hide_banner', '-encoders', capture_output=True, text=True).stdout
    for e in ('libx264', 'libx265', 'aac', 'png', 'prores'):
        if not re.search(r'^\s*\S{6}\s+' + e + r'\s', encoders, flags=re.M):
            raise SystemExit(f'Encodeur manquant dans le FFmpeg transmis : {e}.')
    run(ffprobe, '-version', capture_output=True)
    with tempfile.TemporaryDirectory(prefix='.build-warp-', dir=out) as tmp:
        tmp = Path(tmp)
        stage = tmp / name
        stage.mkdir()
        python = copy_runtime(resolved(args.runtime), stage / 'python')
        # Check that the copied interpreter matches the build interpreter/wheel ABI.
        run(python, '-I', '-B', '-c', f'import sys; assert sys.version_info[:2]=={sys.version_info[:2]!r}')
        inventory = copy_packages(stage / 'packages', args.site)
        app = stage / 'app'
        app.mkdir()
        source_files = list(PROJECT.glob('warp*.py'))
        if not (PROJECT / 'warpiflette.py').is_file():
            raise SystemExit('Point d’entrée WARPIFLETTE absent.')
        for p in source_files:
            shutil.copy2(p, app)
        for p in PROJECT.glob('*.md'):
            shutil.copy2(p, stage)
        (stage / 'bin').mkdir()
        for exe in (ffmpeg, ffprobe):
            shutil.copy2(exe, stage / 'bin' / exe.name)
        for p in avsrc.iterdir():
            if WINDOWS and p.is_file() and p.suffix.lower() == '.dll':
                shutil.copy2(p, stage / 'bin' / p.name)
        (stage / 'licenses').mkdir()
        (stage / 'licenses' / 'bundled-wheels.json').write_text(
            json.dumps(inventory, ensure_ascii=False, indent=2) + '\n', encoding='utf-8'
        )
        if (PROJECT / 'LICENSE').is_file():
            shutil.copy2(PROJECT / 'LICENSE', stage / 'LICENSE')
        for name in ('warpiflette.svg', 'mapping.png', 'export.png'):
            image = PROJECT / 'readme-media' / name
            if image.is_file():
                (stage / 'readme-media').mkdir(exist_ok=True)
                shutil.copy2(image, stage / 'readme-media' / name)
        ff_license = resolved(args.ffmpeg_license)
        shutil.copy2(ff_license, stage / 'licenses' / 'FFmpeg.txt')
        for component in ('x264-COPYING.txt','x265-COPYING.txt'):
            notice = ff_license.parent / component
            if notice.is_file():
                shutil.copy2(notice, stage / 'licenses' / component)
        shutil.copy2(PROJECT / 'packaging' / 'README.md', stage / 'PORTABLE.md')
        demo = app / 'demo'
        demo.mkdir()
        run(stage / 'bin' / f'ffmpeg{suffix}', '-hide_banner', '-v', 'error', '-nostdin',
            '-f','lavfi','-i','testsrc2=size=960x540:rate=25','-f','lavfi','-i','sine=frequency=440:sample_rate=48000',
            '-t','4','-c:v','prores','-threads:v','2','-pix_fmt','yuv422p10le','-c:a','pcm_s16le',
            '-af','volume=0.15', demo / 'Mire-son-ProRes.mov')
        # The ZIP/archive must never include original/user media, resume files or secrets.
        (stage / 'launch.py').write_text(SMOKE, encoding='utf-8')
        shutil.copy2(PROJECT/'packaging'/'recette_portable.py', stage/'recette_portable.py')
        launcher_name = ('Lancer WARPIFLETTE.cmd' if WINDOWS else 'Lancer WARPIFLETTE.command' if MAC else 'lancer-warpiflette')
        launcher = stage / launcher_name
        launcher.write_text(WIN_LAUNCH if WINDOWS else LIN_LAUNCH, encoding='utf-8')
        launcher.chmod(0o755)
        env = os.environ.copy()
        env.update(QT_QPA_PLATFORM='offscreen', LOCALAPPDATA=str(tmp/'settings'),
                   APPDATA=str(tmp/'settings'), XDG_CONFIG_HOME=str(tmp/'config'),
                   XDG_DATA_HOME=str(tmp/'data'), XDG_STATE_HOME=str(tmp/'state'),
                   QT_MEDIA_BACKEND='ffmpeg')
        stage.rename(tmp / 'test déplacement')
        moved = tmp / 'test déplacement'
        p = moved / python.relative_to(stage)
        run(p, '-I', '-B', moved/'launch.py', '--check-bundle', cwd=tmp, env=env, timeout=30)
        run(p, '-I', '-B', moved/'recette_portable.py', moved, cwd=tmp, env=env, timeout=60)
        remainders = [str(x.relative_to(moved)) for x in moved.rglob('*.warpiflette')]
        for item in remainders:
            # Older versions autosave a blank project next to their sources on --smoke.
            if item.replace('\\','/') != 'app/reprise.warpiflette':
                raise SystemExit(f'Fichier de projet inattendu dans le paquet : {item}')
            (moved / item).unlink()
        moved.rename(stage)
        prepared = tmp / delivery.name
        if WINDOWS:
            with zipfile.ZipFile(prepared, 'x', zipfile.ZIP_DEFLATED, compresslevel=3) as archive:
                for p in sorted(stage.rglob('*')):
                    if p.is_file():
                        archive.write(p, p.relative_to(tmp).as_posix())
            with zipfile.ZipFile(prepared) as archive:
                assert archive.testzip() is None
        else:
            with tarfile.open(prepared, 'x:gz', compresslevel=3, dereference=False) as archive:
                archive.add(stage, arcname=name)
            with tarfile.open(prepared, 'r:gz') as archive:
                assert archive.getmember(name + '/' + launcher_name).mode & 0o111
        digest = hashlib.sha256()
        with prepared.open('rb') as f:
            for chunk in iter(lambda: f.read(1024 * 1024), b''):
                digest.update(chunk)
        prepared.rename(delivery)
        sumfile.write_text(f'{digest.hexdigest()}  {delivery.name}\n', encoding='ascii')
    print(delivery)
    print(sumfile)

if __name__ == '__main__':
    main()
