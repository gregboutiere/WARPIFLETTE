"""Provision pinned native CI dependencies. Never publishes artifacts."""
import argparse, hashlib, json, os, platform, re, shutil, subprocess, sys
import tarfile, tempfile, urllib.request, zipfile
from pathlib import Path

GH = 'https://github.com/'
BUILD = 'FFmpeg-Builds/FFmpeg-Builds/releases/download/autobuild-2026-12-17-12-44/'
MAC = 'eugeneware/ffmpeg-static/releases/download/b6.1.1/'
PY = 'astral-sh/python-build-standalone/releases/download/20261215/'
PACKS = {
 'windows-x64': ('win64','zip','0b4070f14d7ab1dc6a04882208493f9b80f7fe8a19cdeca04a70cb3e67c90fed'),
 'linux-x64': ('linux64','tar.xz','4842a9286275fd94dd60f54283968bbd335fecf2bff7ce2d87dcd5dde4d8ce7d'),
}
MAC_FILES = {
 'macos-x64': ('x64','ebdddc936f61e14049a2d4b549a412b8a40deeff6540e58a9f2a2da9e6b18894','fa3add0ce901f7241abe0dfc0155d958fc834aca3f8ce61f87cc712ae669c1e0','2e1d16c72fd74e12063776371da757322f8b77589386532f4fd8634bde7de1af'),
 'macos-arm64': ('arm64','a90e3db6a3fd35f6074b013f948b1aa45b31c6375489d39e572bea3f18336584','bb2db6f5d8cef919da12fbf592119a987202a8c060a886f3cab091f9cab90b64','cb48bf09a11f5fb576cddb0431c8f5ed0a60157a9ec942adffc13907cbe083f2'),
}
RUNTIMES = {
 'linux-x64': ('x86_64-unknown-linux-gnu','482ab7e324d42b0701f9ae88a8a86e9591b84a9a89d69e91d760796474609aad'),
 'macos-x64': ('x86_64-apple-darwin','c6383b7e07bfda82bde259e716b1a66b57e794601bc883c4a60a14d5685fa995'),
 'macos-arm64': ('aarch64-apple-darwin','608715a9847420a9928bdf8d2fb8138b85fdd688880a5f957c25513160597255'),
}
TARGETS = {*PACKS,*MAC_FILES}
def download(asset, dest, digest, entries):
    url = GH + asset
    hashed=hashlib.sha256()
    with urllib.request.urlopen(url,timeout=60) as response, dest.open('xb') as f:
        for chunk in iter(lambda:response.read(1<<20),b''):
            hashed.update(chunk); f.write(chunk)
    if hashed.hexdigest()!=digest:raise ValueError(f'SHA-256 incorrect : {url}')
    entries.append({'url':url,'sha256':digest})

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
            platform_id, fsha,qsha,lsha=MAC_FILES[a.target]
            for upstream,target,sha in [('ffmpeg-',ff/'bin/ffmpeg',fsha),
                                        ('ffprobe-',ff/'bin/ffprobe',qsha),
                                        ('',ff/'LICENSE.txt',lsha)]:
                download(MAC+upstream+'darwin-'+platform_id+('.LICENSE' if not upstream else ''),
                         target,sha,evidence)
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

