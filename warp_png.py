"""Lossless stills from the original media, through the offline mapping renderer."""
from fractions import Fraction
from pathlib import Path
import math,os,struct,subprocess as sp,tempfile,time
from dataclasses import replace
from PySide6.QtGui import QImage,QImageWriter
from warp_core import Warp,ff,media_info,exact,NO_WINDOW
from warp_export_settings import output_size

def export_png(project,out,at,progress=lambda *x:None,cancel=None):
    project.validate()
    source=Path(project.media).resolve(strict=True)
    target=Path(out).resolve()
    if target.suffix.lower()!='.png' or target==source or target.exists():
        raise ValueError('Choisis un nouveau fichier PNG, différent de la source.')
    def check_abort():
        if cancel is not None and cancel.is_set():
            raise InterruptedError('Export annulé.')
    check_abort()
    started=time.monotonic()
    from warp_v1_io import is_still, load_media
    if is_still(source):
        info,source_img=load_media(source)
    else:
        info,source_img=media_info(source),None
    if info['v'].get('color_transfer') in ('smpte2084','arib-std-b67'):
        raise ValueError('Source HDR : convertis le master vers SDR avant l’export PNG.')
    at=Fraction(at)
    if at<0 or float(at)>=info['duration']:
        raise ValueError('L’image demandée est hors du média.')
    ow,oh=output_size(project.export_pick,(project.width,project.height),
                      tuple(project.projector_size) if project.projector_size else None)
    sw,sh=info['w'],info['h']
    if source_img is None:
        relative=max(0.,info['start']+float(at)-info['format_start'])
        seek=f'{math.floor(relative*1e6+1e-4)/1e6:.6f}'
        cmd=[ff('ffmpeg'),'-hide_banner','-nostdin','-v','error','-threads','3',
             '-ss',seek,'-i',str(source),'-map',f"0:{info['v']['index']}",
             '-an','-sn','-dn','-frames:v','1','-pix_fmt','rgb24','-threads','2','-f','rawvideo','pipe:1']
        with tempfile.TemporaryFile() as raw,tempfile.TemporaryFile() as errors:
            proc=sp.Popen(cmd,stdout=raw,stderr=errors,stdin=sp.DEVNULL,creationflags=NO_WINDOW)
            try:
                while proc.poll() is None:
                    check_abort()
                    if time.monotonic()-started>60:raise RuntimeError('Le décodage de l’image n’a pas répondu.')
                    try:proc.wait(timeout=.1)
                    except sp.TimeoutExpired:pass
                if proc.returncode:
                    errors.seek(0)
                    raise RuntimeError(errors.read(1200).decode(errors='replace') or 'Impossible de décoder l’image.')
                raw.seek(0)
                pixels=exact(raw,sw*sh*3)
                if pixels is None:raise RuntimeError('Aucune image décodée à cette position.')
            finally:
                if proc.poll() is None:proc.kill();proc.wait()
        check_abort()
        source_img=QImage(pixels,sw,sh,sw*3,QImage.Format.Format_RGB888)
    check_abort()
    image=QImage(ow,oh,QImage.Format.Format_RGB888)
    if image.isNull():raise RuntimeError('Impossible d’allouer l’image de sortie.')
    Warp(project,sw*float(info['sar']),sh).frame(image,source_img)
    check_abort()
    return _write_png(target,image,ow,oh,progress,started,check_abort)


def export_pattern_png(project,out,kind,title='',clock='',progress=lambda *x:None,cancel=None):
    """Render a calibration pattern at canvas resolution, then apply the normal export mapping."""
    from warp_v1_patterns import pattern_image
    project.validate()
    target=Path(out).resolve()
    if target.suffix.lower()!='.png' or target.exists():
        raise ValueError('Choisis un nouveau fichier PNG.')
    def check_abort():
        if cancel is not None and cancel.is_set():
            raise InterruptedError('Export annulé.')
    check_abort()
    started=time.monotonic()
    p=replace(project,mode='Étirer')
    ow,oh=output_size(p.export_pick,(p.width,p.height),tuple(p.projector_size) or None)
    source=pattern_image(p.width,p.height,kind,title=title,output_size=(ow,oh),clock=clock)
    if source.isNull():raise RuntimeError('Impossible d’allouer la mire.')
    check_abort()
    target_img=QImage(ow,oh,QImage.Format.Format_RGB888)
    if target_img.isNull():raise RuntimeError('Impossible d’allouer l’image de sortie.')
    Warp(p,p.width,p.height).frame(target_img,source)
    check_abort()
    return _write_png(target,target_img,ow,oh,progress,started,check_abort)


def _write_png(target,image,ow,oh,progress,started,check_abort):
    fd,temp=tempfile.mkstemp(prefix='.warp-',suffix='.png',dir=target.parent)
    os.close(fd)
    try:
        writer=QImageWriter(temp,b'png')
        ok=writer.write(image);error=writer.errorString()
        del writer
        if not ok:raise RuntimeError(error)
        # Validate the envelope without allocating a second full-resolution image.
        with open(temp,'rb') as prepared:
            header=prepared.read(24)
            prepared.seek(-12,os.SEEK_END);end=prepared.read(12)
        if (header[:16]!=bytes.fromhex('89504e470d0a1a0a0000000d49484452')
            or struct.unpack('>II',header[16:24])!=(ow,oh)
            or end!=bytes.fromhex('0000000049454e44ae426082')):
            raise RuntimeError('Le PNG produit n’a pas passé la vérification.')
        check_abort()
        os.rename(temp,target) if os.name=='nt' else os.link(temp,target)
        progress(1,1,time.monotonic()-started)
        return dict(frames=1,format='PNG',width=ow,height=oh)
    finally:
        Path(temp).unlink(missing_ok=True)
