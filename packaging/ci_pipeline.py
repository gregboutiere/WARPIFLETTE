#!/usr/bin/env python3
"""Native CI test/build/release gates. Never publishes or modifies an existing release."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess as sp
import sys
import tarfile
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
ASSETS = {
    'windows-x64':'WARPIFLETTE-Windows-x64.zip',
    'linux-x64':'WARPIFLETTE-Linux-x64.tar.gz',
    'macos-x64':'WARPIFLETTE-macOS-Intel.zip',
    'macos-arm64':'WARPIFLETTE-macOS-AppleSilicon.zip',
}
INTERNAL = {
    'windows-x64':'WARPIFLETTE-ci-windows-x64.zip',
    'linux-x64':'WARPIFLETTE-ci-fedora-x64.tar.gz',
    'macos-x64':'WARPIFLETTE-ci-macos-x64.tar.gz',
    'macos-arm64':'WARPIFLETTE-ci-macos-arm64.tar.gz',
}
TAG = re.compile(r'v(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)(?:-(?:[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?', re.ASCII)


def run(*a, **kwargs):
    command=[str(x) for x in a]
    print('+',sp.list2cmdline(command),flush=True)
    return sp.run(command,check=True,**kwargs)


def sha(path):
    digest=hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):digest.update(chunk)
    return digest.hexdigest()


def native_target():
    machine=platform.machine().lower()
    arch={'amd64':'x64','x86_64':'x64','arm64':'arm64','aarch64':'arm64'}.get(machine)
    osname={'Windows':'windows','Linux':'linux','Darwin':'macos'}.get(platform.system())
    return f'{osname}-{arch}'


def write_sum(path):
    digest=sha(path)
    path.with_name(path.name+'.sha256').write_text(f'{digest}  {path.name}\n',encoding='ascii')


def check_sum(path):
    checksum=path.with_name(path.name+'.sha256').read_text(encoding='ascii')
    actual=f'{sha(path)}  {path.name}\n'
    if checksum != actual:
        raise ValueError(f'Checksum invalid or names another file: {path.name}')
    return actual


def tests(toolchain, site, scratch, env):
    checkout=scratch/'Tests déplacés'
    checkout.mkdir()
    scripts=[*ROOT.glob('warp*.py'),*ROOT.glob('test*.py')]
    if not any(f.name=='test_encoder_routes.py' for f in scripts):
        raise ValueError('Core regression tests are missing.')
    for f in scripts:shutil.copy2(f,checkout/f.name)
    demo=checkout/'demo'
    demo.mkdir()
    ext='.exe' if os.name=='nt' else ''
    av=toolchain/'ffmpeg'/'bin'
    run(av/f'ffmpeg{ext}','-v','error','-nostdin',
        '-f','lavfi','-i','testsrc2=size=480x270:rate=25','-f','lavfi','-i','sine=frequency=440:sample_rate=48000',
        '-t','4','-c:v','prores','-threads:v','2','-pix_fmt','yuv422p10le','-c:a','pcm_s16le',demo/'Mire-son-ProRes.mov',
        timeout=120)
    test_env=dict(env,PATH=str(av)+os.pathsep+env.get('PATH',''),PYTHONPATH=str(site))
    for f in sorted(checkout.glob('test*.py')):
        args=['--ui'] if f.name=='test_v1_io.py' else []
        run(sys.executable,'-B',f,*args,cwd=checkout,env=test_env,timeout=420)


def build(target, toolchain, site, out):
    if target!=native_target():
        raise ValueError(f'Expected native {target}, got {native_target()}.')
    toolchain,site=toolchain.resolve(strict=True),site.resolve(strict=True)
    out=out.resolve()
    out.mkdir(parents=True,exist_ok=True)
    publish=out/'publish'
    publish.mkdir(exist_ok=False)
    env=os.environ.copy()
    with tempfile.TemporaryDirectory(prefix='warp-ci-',dir=out) as d:
        scratch=Path(d)
        env.update(QT_QPA_PLATFORM='offscreen',QT_MEDIA_BACKEND='ffmpeg',
                   PYTHONDONTWRITEBYTECODE='1',PYTHONUTF8='1',
                   LOCALAPPDATA=str(scratch/'local-data'),APPDATA=str(scratch/'local-data'),
                   XDG_DATA_HOME=str(scratch/'data'),XDG_CONFIG_HOME=str(scratch/'config'),
                   XDG_CACHE_HOME=str(scratch/'cache'),XDG_STATE_HOME=str(scratch/'state'))
        tests(toolchain,site,scratch,env)
        artifact=publish/ASSETS[target]
        building=scratch/'build'
        av=toolchain/'ffmpeg'
        runtime=[] if target=='windows-x64' else ['--runtime',toolchain/'python']
        run(sys.executable,ROOT/'packaging'/'build_portable.py',
            *runtime,'--site',site,'--ffmpeg-bin',av/'bin','--ffmpeg-license',av/'LICENSE.txt',
            '--label','ci','--output-dir',building,cwd=ROOT,env=env,timeout=1200)
        base=building/INTERNAL[target]
        check_sum(base)
        if target.startswith('macos-'):
            convert=scratch/'convert'
            convert.mkdir()
            with tarfile.open(base,'r:gz') as archive:archive.extractall(convert,filter='data')
            trees=list(convert.iterdir())
            if len(trees)!=1 or not trees[0].is_dir():raise ValueError('Expected one archive root.')
            run('/usr/bin/ditto','-c','-k','--keepParent',trees[0],artifact,timeout=600)
        else:
            shutil.move(base,artifact)
        moved=scratch/'Extrait écran é'
        moved.mkdir()
        if target.startswith('macos-'):
            run('/usr/bin/ditto','-x','-k',artifact,moved,timeout=300)
        elif target=='windows-x64':
            with zipfile.ZipFile(artifact) as archive:archive.extractall(moved)
        else:
            with tarfile.open(artifact,'r:gz') as archive:archive.extractall(moved,filter='data')
        root,=list(moved.iterdir())
        for check in ('licenses/FFmpeg.txt','recette_portable.py','app/warpiflette.py'):
            if not (root/check).is_file() or not (root/check).stat().st_size:
                raise ValueError(f'Missing distribution evidence: {check}')
        # A release candidate must run without the runner Python/FFmpeg in PATH.
        verify=dict(env,PATH=r'C:\Windows\System32;C:\Windows' if os.name=='nt' else '/usr/bin:/bin',
                    PYTHONPATH='')
        if target=='windows-x64':
            launcher=root/'Lancer WARPIFLETTE.cmd'
            py=root/'python'/'python.exe'
            run(r'C:\Windows\System32\cmd.exe','/d','/c',launcher.name,'--check-bundle',cwd=root,env=verify,timeout=60)
        else:
            launcher=root/('Lancer WARPIFLETTE.command' if target.startswith('macos-') else 'lancer-warpiflette')
            py=root/'python'/'bin'/'python3'
            run(launcher,'--check-bundle',cwd=root,env=verify,timeout=60)
        run(py,'-I','-B',root/'recette_portable.py',root,cwd=root,env=verify,timeout=90)
        write_sum(artifact)
        check_sum(artifact)
        # Snapshot actual compiled components for the release's dependency audit.
        options=sp.check_output([str(root/'bin'/('ffmpeg.exe' if os.name=='nt' else 'ffmpeg')),
                                 '-hide_banner','-buildconf'],text=True,stderr=sp.STDOUT)
        if '--enable-nonfree' in options or '--enable-gpl' not in options:
            raise ValueError('Unexpected FFmpeg license/configuration.')
        provenance=toolchain/'provenance.json'
        report={'target':target,'sha256':sha(artifact),'ffmpeg_buildconf':options,
                'requirements':(ROOT/'requirements.txt').read_text(encoding='utf-8'),
                'toolchain':json.loads(provenance.read_text(encoding='utf-8')) if provenance.is_file()
                           else {'note':'See packaging/CI-DEPENDENCIES.md; review exact dependencies before distribution.'},
                'macos_signature':'not Developer ID signed / not notarized' if target.startswith('macos-') else None}
        audit = out / 'audit'
        audit.mkdir(exist_ok=False)
        inventory = json.loads((root / 'licenses' / 'bundled-wheels.json').read_text(encoding='utf-8'))
        (audit / f'{target}-wheel-inventory.json').write_text(
            json.dumps(inventory, indent=2, ensure_ascii=False), encoding='utf-8'
        )
        (audit / f'{target}-build-provenance.json').write_text(
            json.dumps(report, indent=2, ensure_ascii=False), encoding='utf-8'
        )
        artifact.with_name(artifact.name+'.provenance.json').write_text(
            json.dumps(report,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    print(f'Verified: {artifact}',flush=True)


def verify_release(directory):
    expected=set()
    for asset in ASSETS.values():
        expected.update((asset,asset+'.sha256',asset+'.provenance.json'))
    found={f.name for f in directory.iterdir()}
    if found!=expected or any(not f.is_file() or f.is_symlink() for f in directory.iterdir()):
        raise ValueError(f'Unexpected/missing assets: {sorted(found ^ expected)}')
    checks=[]
    for target,asset in ASSETS.items():
        p=directory/asset
        if not p.stat().st_size:raise ValueError(f'Empty release package: {asset}')
        checks.append(check_sum(p))
        report=json.loads((directory/(asset+'.provenance.json')).read_text(encoding='utf-8'))
        config=report.get('ffmpeg_buildconf','')
        if (report.get('target')!=target or report.get('sha256')!=checks[-1].split()[0]
            or '--enable-gpl' not in config or '--enable-nonfree' in config):
            raise ValueError(f'Invalid dependency evidence for {asset}')
    (directory/'SHA256SUMS.txt').write_text(''.join(sorted(checks)),encoding='ascii')


def review(tag,approved,root=ROOT):
    if not TAG.fullmatch(tag) or len(tag)>80:
        raise ValueError('Expected a version tag like v1.0.0, or v1.0.0-rc.1.')
    if approved!='true':raise ValueError('Redistribution review not approved.')
    if not (root/'LICENSE').is_file():raise ValueError('No application license selected by its owner.')
    manifest=root/'packaging'/'redistribution-reviewed.json'
    data=json.loads(manifest.read_text(encoding='utf-8'))
    if data.get('tag')!=tag or not data.get('reviewed_by'):
        raise ValueError('Redistribution review is not for this exact tag.')
    if set(data.get('corresponding_sources',{}))!=set(ASSETS):
        raise ValueError('Record the corresponding sources for all four targets.')
    for url in data['corresponding_sources'].values():
        if not isinstance(url,str) or not re.fullmatch(r'https://[^/\s]+/\S+',url):
            raise ValueError('Corresponding source links must be full HTTPS URLs.')


def main():
    parser=argparse.ArgumentParser()
    actions=parser.add_subparsers(dest='command',required=True)
    b=actions.add_parser('build')
    b.add_argument('target',choices=ASSETS)
    b.add_argument('--toolchain',required=True,type=Path)
    b.add_argument('--site',required=True,type=Path)
    b.add_argument('--output',required=True,type=Path)
    v=actions.add_parser('verify-release')
    v.add_argument('directory',type=Path)
    g=actions.add_parser('review')
    g.add_argument('--tag',required=True)
    g.add_argument('--approved',default='')
    a=parser.parse_args()
    if a.command=='build':build(a.target,a.toolchain,a.site,a.output)
    elif a.command=='verify-release':verify_release(a.directory)
    else:review(a.tag,a.approved)


if __name__=='__main__':
    main()
