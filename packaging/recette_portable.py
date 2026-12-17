#!/usr/bin/env python3
"""Run against the Python bundled in an extracted WARPIFLETTE candidate."""
import os
from pathlib import Path
import sys
import tempfile
from fractions import Fraction

root=Path(sys.argv[1]).resolve(strict=True)
assert Path(sys.executable).resolve().is_relative_to(root/'python'), 'Use the bundled Python.'
os.environ['PATH']=str(root/'bin')+os.pathsep+os.environ.get('PATH','')
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
os.environ['QT_MEDIA_BACKEND']='ffmpeg'
sys.path[:0]=[str(root/'app'),str(root/'packages')]
from PySide6.QtCore import QEventLoop,QTimer,QUrl
from PySide6.QtWidgets import QApplication
from PySide6.QtMultimedia import QMediaPlayer,QVideoSink
from warp_core import Project,export,ff,probe
from warp_png import export_png
from warp_export_settings import ExportSelection
from warp_encoder import hardware_candidates

app=QApplication([])
assert app.screens(), 'Qt did not report a screen'
for tool in ('ffmpeg','ffprobe'):
    assert Path(ff(tool)).resolve().parent==root/'bin'
import subprocess
listing=subprocess.check_output([ff('ffmpeg'),'-hide_banner','-encoders'],text=True)
print('Candidats FFmpeg (pas preuve de GPU) :', [r.label for r in hardware_candidates(Project(bitrate_mode='VBR plafonné'),listing)])
source=root/'app'/'demo'/'Mire-son-ProRes.mov'
player=QMediaPlayer()
sink=QVideoSink()
loop=QEventLoop()
frames=[]
sink.videoFrameChanged.connect(lambda f: frames.append(f.startTime()) if f.isValid() else None)
player.setVideoSink(sink)
player.setSource(QUrl.fromLocalFile(str(source)))
QTimer.singleShot(5000,loop.quit)
player.positionChanged.connect(lambda n: loop.quit() if n>=200 and frames else None)
player.play();loop.exec()
assert len(frames)>=2 and player.position()>=200 and player.hasAudio(), player.errorString()
player.stop()
with tempfile.TemporaryDirectory(prefix='WARPIFLETTE recette écran é ') as d:
    p=Project(media=str(source),width=320,height=180,direct_copy=False,
              export_pick=ExportSelection(resolution='canvas'))
    video=Path(d)/'Rendu partiel é.mp4'
    result=export(p,video,interval=(Fraction(1),Fraction(2)))
    assert result['route']=='CPU' and result['frames']==25 and result['audio']
    streams=probe(video)['streams']
    assert [s['codec_name'] for s in streams]==['h264','aac']
    assert all(abs(float(s['duration'])-1)<.001 for s in streams)
    png=Path(d)/'Mire é.png'
    export_png(p,png,Fraction(1))
    assert (probe(png)['streams'][0]['width'],probe(png)['streams'][0]['height'])==(320,180)
print('Lecture vidéo Qt, piste audio détectée, export H.264/AAC partiel et PNG : OK')
