"""Provision pinned native CI dependencies. Never publishes artifacts."""
import argparse, hashlib, json, os, platform, re, shutil, subprocess, sys
import tarfile, tempfile, time, urllib.error, urllib.request, zipfile
from pathlib import Path

GH = 'https://github.com/'
BUILD = 'FFmpeg-Builds/FFmpeg-Builds/releases/download/autobuild-2026-12-17-12-44/'
PY = 'astral-sh/python-build-standalone/releases/download/20261215/'
PACKS = {
 'windows-x64': ('win64','zip','0b4070f14d7ab1dc6a04882208493f9b80f7fe8a19cdeca04a70cb3e67c90fed'),
 'linux-x64': ('linux64','tar.xz','4842a9286275fd94dd60f54283968bbd335fecf2bff7ce2d87dcd5dde4d8ce7d'),
}
RUNTIMES = {
 'linux-x64': ('x86_64-unknown-linux-gnu','482ab7e324d42b0701f9ae88a8a86e9591b84a9a89d69e91d760796474609aad'),
 'macos-x64': ('x86_64-apple-darwin','c6383b7e07bfda82bde259e716b1a66b57e794601bc883c4a60a14d5685fa995'),
 'macos-arm64': ('aarch64-apple-darwin','608715a9847420a9928bdf8d2fb8138b85fdd688880a5f957c25513160597255'),
}
TARGETS = {*PACKS,"macos-x64","macos-arm64"}
def download(asset, dest, digest, entries):
    url = asset if asset.startswith('https://') else GH + asset
    partial = dest.with_name(dest.name + '.partial')
    for attempt in range(4):
        print(f'Downloading {url} (attempt {attempt + 1}/4)', flush=True)
        hashed = hashlib.sha256()
        try:
            with urllib.request.urlopen(url, timeout=60) as response, partial.open('xb') as f:
                for chunk in iter(lambda: response.read(1 << 20), b''):
                    hashed.update(chunk)
                    f.write(chunk)
        except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
            partial.unlink(missing_ok=True)
            if isinstance(error, urllib.error.HTTPError) and error.code not in {408, 429, 500, 502, 503, 504}:
                raise
            if attempt == 3:
                raise
            time.sleep(3 * (attempt + 1))
            continue
        if hashed.hexdigest() != digest:
            partial.unlink()
            raise ValueError(f'SHA-256 incorrect : {url}')
        partial.replace(dest)
        entries.append({'url': url, 'sha256': digest})
        return

def unpack_ff(source,dest,suffix):
    opener=zipfile.ZipFile if source.suffix=='.zip' else tarfile.open
    with opener(source) as bundle:
        is_zip=isinstance(bundle,zipfile.ZipFile)
        names=bundle.namelist() if is_zip else bundle.getnames()
        for name,path in [('ffmpeg'+suffix,dest/'bin'/('ffmpeg'+suffix)),
                          ('ffprobe'+suffix,dest/'bin'/('ffprobe'+suffix)),
                          ('LICENSE.txt',dest/'LICENSE.txt')]:
            found=[p for p in names if p.rsplit('/',1)[-1]==name]
            if len(found)!=1: raise ValueError(f'Membre absent/dupliqué : {name}')
            if not is_zip and not bundle.getmember(found[0]).isfile(): raise ValueError(f'Membre spécial : {name}')
            reader=bundle.open(found[0]) if is_zip else bundle.extractfile(found[0])
            with reader as src,path.open('xb') as dst:shutil.copyfileobj(src,dst)

def output(*args):
    return subprocess.check_output(args,text=True,encoding='utf-8',errors='replace',timeout=30)
def check(dest,target,suffix):
    f=dest/'bin'/('ffmpeg'+suffix)
    q=dest/'bin'/('ffprobe'+suffix)
    for exe in (f,q):
        exe.chmod(0o755)
        if target.startswith('macos'):
            expected_arch='arm64' if target.endswith('arm64') else 'x86_64'
            if expected_arch not in output('/usr/bin/lipo','-archs',str(exe)).split():
                raise ValueError(f'Architecture native absente : {exe.name}')
            for line in output('/usr/bin/otool','-L',str(exe)).splitlines():
                if line[:1].isspace() and not line.strip().startswith(('/usr/lib/','/System/Library/')):
                    raise ValueError(f'Bibliothèque non système : {line.strip()}')
        config=output(str(exe),'-buildconf')
        if not re.search(r'(?m)^\s*--enable-gpl\s*$',config) or '--enable-nonfree' in config:
            raise ValueError(f'Configuration non redistribuable : {exe.name}')
    table=output(str(f),'-hide_banner','-encoders')
    for encoder in ('libx264','libx265','aac','png','prores'):
        if not re.search(r'(?m)^\s*\S{6}\s+'+encoder+r'\s',table):
            raise ValueError(f'Encodeur manquant : {encoder}')
    return [output(str(exe),'-version') for exe in (f,q)]

MAC_SOURCES = {
    'ffmpeg': ('https://ffmpeg.org/releases/ffmpeg-8.0.1.tar.xz','05ee0b03119b45c0bdb4df654b96802e909e0a752f72e4fe3794f487229e5a41'),
    'x264': ('https://codeload.github.com/mirror/x264/tar.gz/c24e06c2e184345ceb33eb20a15d1024d9fd3497','090d730e867fc63631782a1287974635d1237d0fa7c6fd1d09fd543620a56689'),
    'x265': ('https://codeload.github.com/Multicorewareinc/x265/tar.gz/03b580390cc9dd42cdf98bde0d29bd2022087e8c','6934d4698876881d09ba47ff7b94e4e9bdb0afed46f9d368e55c12045db4f350'),
}
def build_mac(temp, ff, evidence, target):
    architecture = {'macos-arm64': 'arm64', 'macos-x64': 'x86_64'}[target]
    for tool in ('cmake','pkg-config','make','clang','clang++'):
        if not shutil.which(tool):
            raise RuntimeError(f'Outil de compilation macOS absent : {tool}')
    sources={}
    for name,(url, sha) in MAC_SOURCES.items():
        dest=temp/name
        dest.mkdir()
        archive=temp/(name+'.tar')
        download(url,archive,sha,evidence)
        with tarfile.open(archive) as tar:
            tar.extractall(dest,filter='data')
        children=list(dest.iterdir())
        if len(children)!=1 or not children[0].is_dir():
            raise ValueError(f'Structure de sources inattendue : {name}')
        sources[name]=children[0]
    prefix=temp/'prefix'
    jobs=str(max(2, min(os.cpu_count() or 2, 8)))
    env={**os.environ,'MACOSX_DEPLOYMENT_TARGET':'13.0','LC_ALL':'C',
         'PKG_CONFIG_LIBDIR':str(prefix/'lib/pkgconfig'),'PKG_CONFIG_PATH':''}
    def build(where,*cmd):
        print('+',*cmd,flush=True)
        subprocess.run(cmd,cwd=where,env=env,check=True,timeout=900)
    cx=sources['x264']
    build(cx,'./configure',f'--prefix={prefix}','--enable-static','--disable-cli','--disable-asm','--enable-pic')
    build(cx,'make','-j'+jobs,'install')
    hx=sources['x265']
    build(hx,'cmake','-S','source','-B','warp-build','-DCMAKE_BUILD_TYPE=Release',
          f'-DCMAKE_INSTALL_PREFIX={prefix}','-DCMAKE_INSTALL_LIBDIR=lib',
          f'-DCMAKE_OSX_ARCHITECTURES={architecture}','-DCMAKE_POSITION_INDEPENDENT_CODE=ON',
          '-DCMAKE_POLICY_VERSION_MINIMUM=3.5',
          '-DENABLE_SHARED=OFF','-DENABLE_CLI=OFF','-DENABLE_ASSEMBLY=OFF')
    build(hx,'cmake','--build','warp-build','--parallel',jobs)
    build(hx,'cmake','--install','warp-build')
    av=sources['ffmpeg']
    build(av,'./configure',f'--prefix={prefix}','--enable-gpl','--disable-autodetect',
          '--disable-shared','--enable-static','--disable-doc','--disable-ffplay','--disable-debug',
          '--enable-videotoolbox','--enable-audiotoolbox','--enable-zlib',
          '--pkg-config-flags=--static','--enable-libx264','--enable-libx265','--extra-libs=-lc++')
    build(av,'make','-j'+jobs,'ffmpeg','ffprobe')
    for exe in ('ffmpeg','ffprobe'):
        shutil.copy2(av/exe,ff/'bin'/exe)
    shutil.copy2(av/'COPYING.GPLv2',ff/'LICENSE.txt')
    for lib in ('x264','x265'):
        shutil.copy2(sources[lib]/'COPYING',ff/f'{lib}-COPYING.txt')
    evidence.append({'build_recipe':'packaging/ci_toolchain.py:build_mac',
                     'macos_deployment_target':'13.0','architecture':architecture,'static_codecs':['libx264','libx265']})

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--target',choices=sorted(TARGETS),required=True)
    parser.add_argument('--output',type=Path,required=True)
    a=parser.parse_args()
    arch={'amd64':'x64','x86_64':'x64','arm64':'arm64','aarch64':'arm64'}.get(platform.machine().lower())
    native={'Windows':'windows','Linux':'linux','Darwin':'macos'}.get(platform.system())
    if a.target!=f'{native}-{arch}' or sys.version_info[:2]!=(3,12):
        parser.error('Lancer sur l’architecture demandée avec Python 3.12 natif.')
    root=a.output.resolve()
    if root.exists():parser.error('Le dossier de sortie doit être neuf.')
    root.parent.mkdir(parents=True,exist_ok=True)
    evidence=[]
    with tempfile.TemporaryDirectory(prefix='.toolchain-',dir=root.parent) as temp:
        t=Path(temp); work=t/'staged'; ff=work/'ffmpeg'; (ff/'bin').mkdir(parents=True)
        suffix='.exe' if native=='windows' else ''
        if a.target in PACKS:
            flavor,ext,sha=PACKS[a.target]
            name=f'ffmpeg-n8.1.4-42-g989534991c-{flavor}-gpl-8.1.{ext}'
            archive=t/name
            download(BUILD+name,archive,sha,evidence)
            unpack_ff(archive,ff,suffix)
        else:
            build_mac(t,ff,evidence,a.target)
        versions=check(ff,a.target,suffix)
        if a.target in RUNTIMES:
            triple,sha=RUNTIMES[a.target]
            archive=t/'python.tar.gz'
            download(PY+f'cpython-3.12.16%2B20261215-{triple}-install_only_stripped.tar.gz',
                     archive,sha,evidence)
            with tarfile.open(archive) as tar:tar.extractall(work,filter='data')
            actual=output(str(work/'python/bin/python3'),'-I','-c','import sys;print(sys.version.split()[0])').strip()
            if actual!='3.12.16':raise ValueError('Version du runtime inattendue.')
        (work/'provenance.json').write_text(json.dumps({
            'target':a.target,'runner_python':platform.python_version(),'assets':evidence,'ffmpeg':versions,
            'redistribution_review':'License notices only. Corresponding source and signature/notarization not verified.',
        },indent=2)+'\n',encoding='utf-8')
        work.rename(root)
    print(root)
if __name__=='__main__': main()

