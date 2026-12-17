"""Still export, original-frame pixels and both UI paths."""
from dataclasses import replace
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from time import perf_counter,sleep
from unittest.mock import patch
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication,QFileDialog
from warpiflette import Main,STYLE
from warp_core import Project,Warp,media_info
from warp_export_settings import ExportSelection
from warp_png import export_png
from test_warpiflette import run

app=QApplication([])
app.setStyle('Fusion');app.setStyleSheet(STYLE)
rate=Fraction(30000,1001)

def wait(pred):
    end=perf_counter()+7
    while perf_counter()<end:
        app.processEvents()
        if pred():return
        sleep(.012)
    assert pred()

def rgb(path):
    im=QImage(str(path)).convertToFormat(QImage.Format.Format_RGB888)
    assert not im.isNull()
    return im

with TemporaryDirectory(prefix='warp-still-') as name:
    d=Path(name);src=d/'Images.mkv'
    run('-f','lavfi','-i','color=blue:s=320x180:r=30000/1001:d=1',
        '-vf',"drawbox=x=0:y=0:w=iw:h=ih:c=white:t=fill:enable='eq(n,7)',drawbox=x=0:y=0:w=iw:h=ih:c=red:t=fill:enable='eq(n,12)'",
        '-an','-c:v','ffv1','-g','18','-y',src)
    p=Project(media=str(src),width=320,height=180,
              export_pick=ExportSelection(resolution='custom',width=384,height=256),
              quad=[[.05,.05],[.94,.04],[.95,.94],[.03,.96]],mesh_on=True,
              masks_on=True,masks=[dict(points=[[.25,.25],[.5,.25],[.5,.55],[.25,.55]],enabled=True,invert=False,feather=11)],
              export_aa=4,export_filter='Lanczos',supersample=1.5)
    p.mesh_points[1]=[.5,-.05]
    a=d/'selected.png';r=export_png(p,a,Fraction(7)/rate)
    assert r==dict(frames=1,format='PNG',width=384,height=256)
    frame=rgb(a)
    raw=run('-i',src,'-vf',"select='eq(n,7)'",'-frames:v','1','-pix_fmt','rgb24','-f','rawvideo','pipe:1')
    orig=QImage(raw,320,180,960,QImage.Format.Format_RGB888)
    expected=QImage(384,256,QImage.Format.Format_RGB888)
    Warp(p,320,180).frame(expected,orig)
    assert bytes(frame.constBits())==bytes(expected.constBits())
    assert frame.pixelColor(192,8).red()<5
    assert frame.pixelColor(143,106).red()<13
    assert frame.pixelColor(290,126).red()>235
    try:export_png(p,a,Fraction(7)/rate)
    except ValueError:pass
    else:raise AssertionError('must not overwrite')
    cancel=Event();cancel.set()
    try:export_png(p,d/'cancelled.png',Fraction(7)/rate,cancel=cancel)
    except InterruptedError:pass
    else:raise AssertionError('must cancel')
    assert not (d/'cancelled.png').exists()

    import warpiflette
    warpiflette.confirm_export_plan=lambda *args:True
    warpiflette.show_export_report=lambda *args:None
    u=Main();u.confirm_leave=lambda:True;u.autosave=lambda:None;u.autosave=lambda:None
    u.calibration.setCurrentIndex(0);u.p=p;u.info=media_info(src);u.reset_transport();u.sync();u.show();app.processEvents()
    try:
        assert u.camera.isEnabled() and u.camera.property('glyph')=='camera'
        u.timeline.set_selection(7,8)
        assert u.export_scope.currentData()=='range' and u.bake.text()=='Exporter PNG'
        assert not u.profile.isEnabled() and not u.audio_codec_pick.isEnabled() and not u.accel_test.isEnabled()
        assert u.export_size_pick.isEnabled() and u.export_aa_row.isEnabled()
        assert u.p.export_aa==4 and u.p.export_pick.width==384 and u.p.crf==18
        selected=d/'ui selected.png';still=d/'ui camera.png'
        with patch.object(QFileDialog,'getSaveFileName',return_value=(str(selected),'PNG (*.png)')) as dlg:
            u.bake.click();wait(lambda:u.busy is None)
            assert 'PNG' in dlg.call_args.args[3]
        assert selected.is_file(),u.statusBar().currentMessage()
        selected_image=rgb(selected)
        assert bytes(selected_image.constBits())==bytes(frame.constBits())
        u.timeline.set_head(12)
        with patch.object(QFileDialog,'getSaveFileName',return_value=(str(still),'PNG (*.png)')):
            u.camera.click();wait(lambda:u.busy is None)
        assert still.is_file() and (u.timeline.first,u.timeline.last)==(7,8)
        c=rgb(still).pixelColor(290,126)
        assert c.red()>220 and c.blue()<35 and c.green()<35
        u.timeline.set_selection(7,10)
        assert u.bake.text()=='Exporter MP4' and u.profile.isEnabled() and u.audio_codec_pick.isEnabled()
        assert u.p.export_pick.width==384 and u.p.export_aa==4 and u.p.crf==18
        print('PNG exact 384x256, source frame, mesh, mask, antialias and SS pixel-match, no overwrite, cancel, both controls and MP4 restoration: OK')
    finally:u.close();app.processEvents()
