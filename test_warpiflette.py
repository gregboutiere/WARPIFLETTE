
"""Windows acceptance smoke: synthetic ProRes + PCM -> projective MP4 with sound."""
from dataclasses import replace
from pathlib import Path
from fractions import Fraction
import array, json, os, subprocess as sp, tempfile, time, threading
from PySide6.QtCore import Qt,QUrl
from PySide6.QtGui import QImage, QColor
from PySide6.QtWidgets import QApplication
from warp_core import Project,Warp,ff,probe,export,valid_quad
from warpiflette import Main

def run(*a):
    return sp.run([ff('ffmpeg'),'-hide_banner','-v','error',*map(str,a)],check=True,capture_output=True,timeout=120).stdout

def geometry():
    p=Project(width=160,height=96,quad=[[.25,.25],[.8,.14],[.9,.85],[.16,.85]],mode='Étirer')
    source=QImage(100,50,QImage.Format.Format_RGB888);source.fill(QColor('red'))
    out=QImage(160,96,QImage.Format.Format_RGB888);Warp(p,100,50).frame(out,source)
    assert out.pixelColor(0,0).name()=='#000000'
    assert out.pixelColor(80,48).name()=='#ff0000'
    assert not valid_quad([[0,0],[1,1],[1,0],[0,1]])
    assert not valid_quad([[0,0],[1,0],[1,0],[0,1]])

def wait(app,condition,seconds=12):
    until=time.monotonic()+seconds
    while time.monotonic()<until:
        app.processEvents()
        if condition():return
        time.sleep(.025)
    raise RuntimeError('Aucune image reçue par le lecteur Qt dans le délai.')

def make_media(path,size='1920x1080'):
    # Short tone begins at 0.417s; bright video flash starts at frame 10 (10×1001/24000).
    run('-f','lavfi','-i',f"color=black:s={size}:r=24000/1001:d=1.2",
        '-f','lavfi','-i',"aevalsrc=if(between(t\\,0.417\\,0.49)\\,0.7*sin(2*PI*1000*t)\\,0):s=48000:d=1.2",
        '-vf',"drawbox=x=0:y=0:w=iw:h=ih:color=white:t=fill:enable='between(n,10,12)'",
        '-c:v','prores_ks','-profile:v','2','-pix_fmt','yuv422p10le','-threads','3',
        '-c:a','pcm_s16le','-shortest',path)

def verify_clap(path):
    raw=run('-i',path,'-map','0:a:0','-ac','1','-ar','48000','-f','s16le','pipe:1')
    s=array.array('h');s.frombytes(raw)
    onset=next(i for i,x in enumerate(s) if abs(x)>3500)/48000
    raw=run('-i',path,'-map','0:v:0','-vf','crop=64:64:(in_w-64)/2:(in_h-64)/2,scale=1:1,format=gray','-threads','1','-f','rawvideo','pipe:1')
    flashes=[i for i,x in enumerate(raw) if x>180]
    assert flashes and flashes[0]==10,flashes
    assert abs(flashes[0]*1001/24000-onset)<.025,(flashes,onset)
    print(f'Flash/son : écart {(onset-flashes[0]*1001/24000)*1000:.1f} ms.')

def check_vfr(directory):
    source=directory/'Telephone VFR.mov'
    run('-f','lavfi','-i','color=black:s=320x180:r=24000/1001:d=4',
        '-f','lavfi','-i',r"aevalsrc=if(between(t\,1.001\,1.07)\,0.7*sin(2*PI*1000*t)\,0):s=48000:d=4",
        '-vf',r"drawbox=x=0:y=0:w=iw:h=ih:color=white:t=fill:enable='between(n,24,28)',select='not(eq(mod(n,3),1))'",
        '-fps_mode','vfr','-c:v','libx264','-threads','2','-pix_fmt','yuv420p','-c:a','pcm_s16le',source)
    doc=probe(source)
    raw=doc['streams'][0]
    assert raw['r_frame_rate']!=raw['avg_frame_rate'],raw
    target=directory/'Telephone CFR.mp4'
    result=export(Project(media=str(source),width=320,height=180),target)
    tempo=float(Fraction(result['fps']))
    out=probe(target)['streams'][0]
    assert Fraction(out['avg_frame_rate'])==Fraction(out['r_frame_rate'])
    sound=run('-i',target,'-map','0:a:0','-ac','1','-ar','48000','-f','s16le','pipe:1')
    s=array.array('h');s.frombytes(sound)
    onset=next(i for i,x in enumerate(s) if abs(x)>3500)/48000
    frames=run('-i',target,'-map','0:v:0','-vf','scale=1:1,format=gray','-threads','1','-f','rawvideo','pipe:1')
    visible=next(i for i,x in enumerate(frames) if x>180)/tempo
    assert abs(visible-onset)<=1/tempo,(visible,onset,tempo)
    assert abs(result['duration']-4)<2/tempo,result
    print(f'VFR → CFR : {tempo:.3f} i/s, flash/son à {abs(visible-onset)*1000:.1f} ms (moins d’une image).')


def main():
    app=QApplication([])
    geometry()
    with tempfile.TemporaryDirectory(prefix='warpiflette-test-') as name:
        d=Path(name);src=d/'Master ProRes.mov';make_media(src)
        p=Project(media=str(src),width=640,height=360,quad=[[.18,.15],[.93,.26],[.84,.85],[.12,.91]],mode='Étirer')
        f=d/'Projet.warpiflette';p.save(f);assert Project.load(f)==p
        ui=Main();ui.confirm_leave=lambda:True;ui.autosave=lambda:None;ui.show()
        # A temporary session does not overwrite the user's own recovery file.
        ui.autosave=lambda:None
        ui.saves.stop();ui.saves.timeout.disconnect()
        try:
            ui.p=Project.load(f);ui.sync();ui.set_media(src)
            wait(app,lambda:not ui.image.isNull() and ui.player.position()>100)
            assert ui.image.width()==1920
            ui.project();wait(app,lambda:ui.output.isVisible())
            ui.output.hide();ui.calibration.setCurrentText('Damier');app.processEvents();assert not ui.grid_image.isNull()
            print('Fenêtre Qt, lecture ProRes avec PCM, aperçu et fenêtre de projection : OK.')
        finally:
            ui.player.stop();ui.player.setSource(QUrl());ui.saves.stop();ui.close();app.processEvents()
        target=d/'Sortie test.mp4';result=export(p,target)
        assert result['audio'] and result['fps']=='24000/1001' and result['frames']==int(probe(src)['streams'][0]['nb_frames']),result
        verify_clap(target)
        print('Quad, JSON, 23,976 i/s, H.264 + AAC :',result)
        raw=run('-ss','0.45','-i',target,'-frames:v','1','-pix_fmt','rgb24','-f','rawvideo','pipe:1')
        assert max(raw[:3])<10,raw[:3]
        center=(360//2*640+640//2)*3
        assert min(raw[center:center+3])>200,raw[center:center+3]
        cancel=threading.Event();cancel.set()
        try:export(p,d/'Annule.mp4',cancel=cancel)
        except InterruptedError:pass
        else:raise AssertionError('Annulation ignorée.')
        assert not (d/'Annule.mp4').exists() and not list(d.glob('.warp-*.mp4'))
        if os.getenv('WARP_UHD')=='1':
            target=d/'Sortie UHD.mp4'
            result=export(replace(p,width=3840,height=2160,profile='h265'),target)
            stream=probe(target)['streams'][0]
            assert(stream['width'],stream['height'],stream['codec_name'])==(3840,2160,'hevc')
            verify_clap(target);print('UHD HEVC + AAC :',result)
        check_vfr(d)
        print('WARPIFLETTE — recette automatisée réussie.')

if __name__=='__main__':main()

