"""Transport plus independent audio/video check from a mid-media cut."""
import faulthandler
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter,sleep
from array import array
from PySide6.QtCore import QPoint,Qt,QUrl, QEvent
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from PySide6.QtMultimedia import QMediaPlayer
from warpiflette import Main
from warp_core import Project,export,probe,media_info
from warp_transport import count_for,rate_for,label,parse,export_span
from warp_export_settings import ExportSelection
from test_warpiflette import run

faulthandler.dump_traceback_later(60)
app=QApplication([])
rate=Fraction(30000,1001)
assert label(1800,rate)=='00:01:00:00'
assert parse('00:01:00:00',rate)==1800
assert parse('00:00:00:23',Fraction(24000,1001))==23

def wait(pred,seconds=4):
    until=perf_counter()+seconds
    while perf_counter()<until:
        app.processEvents()
        if pred():return
        sleep(.012)
    assert pred()

with TemporaryDirectory(prefix='warp-transport-') as name:
    path=Path(name);src=path/'Flash-offset.mkv'
    # Frame 205 has its own dark-grey mark. Frame 215 starts the flash and tone.
    flash=float(215/rate)
    # Audio track has its own start time; tone is aligned with the flash in source time.
    offset=.24
    run('-f','lavfi','-i','color=black:s=320x180:r=30000/1001:d=18',
        '-itsoffset',str(offset),'-f','lavfi','-i',
        f"aevalsrc=if(between(t\\,{flash-offset:.9f}\\,{flash-offset+.2:.9f})+between(t\\,{float(16/rate)-offset:.9f}\\,{float(18/rate)-offset:.9f})\\,0.65*sin(2*PI*880*t)\\,0):s=44100:d=17",
        '-vf',"drawbox=x=0:y=0:w=iw:h=ih:c=gray:t=fill:enable='eq(n,205)',drawbox=x=0:y=0:w=iw:h=ih:c=white:t=fill:enable='between(n,215,220)+between(n,16,18)'",
        '-c:v','ffv1','-g','28','-c:a','pcm_s16le','-y',src)
    info=media_info(src)
    assert rate_for(info)==rate,(rate_for(info),info)
    whole=count_for(info)
    assert whole>=530
    q=ExportSelection(resolution='custom',width=384,height=216)
    p=Project(media=str(src),width=320,height=180,export_pick=q,export_aa=2,
              quad=[[.05,.05],[.95,.05],[.95,.95],[.05,.95]],direct_copy=True)
    clip=path/'Range.mp4'
    select=export_span('range',0,205,256,info)
    res=export(p,clip,interval=select)
    assert res['frames']==51 and res['audio'] and res['route']=='CPU',res
    video=run('-i',clip,'-an','-pix_fmt','gray','-f','rawvideo','pipe:1')
    pixels=[video[i*384*216+108*384+192] for i in range(51)]
    assert 95<=pixels[0]<=175 and pixels[1]<40,pixels[:12]
    assert video[0]<20
    first_flash=next(i for i,v in enumerate(pixels) if v>=210)
    samples=array('h',run('-i',clip,'-vn','-ac','1','-ar','48000','-f','s16le','pipe:1'))
    tone=next(i for i,v in enumerate(samples) if abs(v)>3000)/48000
    assert first_flash==10 and abs(tone-float(first_flash/rate))<.025,(first_flash,tone)
    streams=probe(clip)['streams']
    assert (streams[0]['width'],streams[0]['height'],streams[0]['avg_frame_rate'],streams[1]['sample_rate'])==(384,216,'30000/1001','48000')
    early=path/'Leading-silence.mp4'
    export(p,early,interval=export_span('range',0,2,34,info))
    ep=array('h',run('-i',early,'-vn','-ac','1','-ar','48000','-f','s16le','pipe:1'))
    tone_early=next(i for i,v in enumerate(ep) if abs(v)>3000)/48000
    assert abs(tone_early-float(14/rate))<.025,tone_early
    quick=export_span('quick',205,0,whole,info)
    cut=path/'Quick.mp4'
    fast=export(p,cut,interval=quick)
    assert fast['frames']==299 and 9.95<fast['duration']<=10 and fast['audio'],fast
    tail=export_span('quick',whole-2,0,whole,info)
    tailres=export(p,path/'Tail.mp4',interval=tail)
    assert 1<=tailres['frames']<=2,tailres
    print(f'Partial: exact source frame, {first_flash} frames to flash, audio delta {1000*(tone-float(first_flash/rate)):.1f} ms, quick {fast["duration"]:.3f}s and tail.',flush=True)

    ui=Main();ui.confirm_leave=lambda:True;ui.autosave=lambda:None;ui.show()
    try:
        ui.audio.setMuted(True);ui.set_media(src)
        wait(lambda:ui.player.duration()>0 and not ui.image.isNull())
        ui.player.pause()
        wait(lambda:ui.player.playbackState()==QMediaPlayer.PlaybackState.PausedState and ui.player.isSeekable())
        ui.seek_frame(205)
        wait(lambda:95 <= ui.image.pixelColor(160,90).red() <= 175)
        ui.preview.setFocus();QTest.keyClick(ui.preview,Qt.Key.Key_I)
        assert ui.timeline.first==205
        ui.seek_frame(255);QTest.keyClick(ui.preview,Qt.Key.Key_O)
        assert ui.timeline.last==256 and ui.p.in_frame==205 and ui.p.out_frame==256
        ui.timecode.setText('00:00:07:05');ui.enter_timecode()
        assert ui.timeline.head==215
        wait(lambda:ui.image.pixelColor(160,90).red()>=210)
        ui.step(-1);assert ui.timeline.head==214
        wait(lambda:ui.image.pixelColor(160,90).red()<40)
        ui.step(1);assert ui.timeline.head==215
        wait(lambda:ui.image.pixelColor(160,90).red()>=210)
        at=QPoint(round(ui.timeline.x(205)),4);dest=QPoint(round(ui.timeline.x(160)),4)
        QTest.mousePress(ui.timeline,Qt.MouseButton.LeftButton,pos=at)
        QTest.mouseMove(ui.timeline,dest);QTest.mouseRelease(ui.timeline,Qt.MouseButton.LeftButton,pos=dest)
        assert abs(ui.timeline.first-160)<=1
        at=QPoint(round(ui.timeline.x(256)),ui.timeline.height()-5);dest=QPoint(round(ui.timeline.x(225)),ui.timeline.height()-5)
        QTest.mousePress(ui.timeline,Qt.MouseButton.LeftButton,pos=at)
        QTest.mouseMove(ui.timeline,dest);QTest.mouseRelease(ui.timeline,Qt.MouseButton.LeftButton,pos=dest)
        assert abs(ui.timeline.last-225)<=1
        ui.timeline.set_selection(205,220)
        ui.seek_frame(218);ui.range_loop.click();ui.player.play()
        wait(lambda:ui.timeline.head<=211)
        assert ui.timeline.head>=205
        ui.player.pause();ui.mark_range('all')
        assert (ui.timeline.first,ui.timeline.last)==(0,whole) and ui.p.out_frame is None
        print('Transport: In/Out keyboard + draggable handles, timecode, stepping, loop playback and reset OK.',flush=True)
    finally:
        ui.player.stop();ui.player.setSource(QUrl());ui.close();ui.deleteLater()
        app.sendPostedEvents(None,QEvent.Type.DeferredDelete);app.processEvents()

faulthandler.cancel_dump_traceback_later()
