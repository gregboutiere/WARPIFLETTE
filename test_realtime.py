"""Tests Windows/offscreen du rendu direct, sans aucun encodeur GPU."""
import copy
from time import perf_counter,sleep
from PySide6.QtCore import QPointF
from PySide6.QtGui import QImage
from PySide6.QtMultimedia import QVideoFrame
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from warpiflette import Main
from warp_core import Warp
from warp_geometry import Raster
from test_v03 import drag
from statistics import median

def until(pred,limit=4000):
    end=perf_counter()+limit/1000
    while not pred() and perf_counter()<end:
        app.processEvents();sleep(.008)
    if not pred(): print([(v.isVisible(),v.in_flight,v.request_key,v.last_error) for v in (u.preview,u.output)],u.statusBar().currentMessage(),flush=True)
    assert pred()

app=QApplication([])
u=Main();u.confirm_leave=lambda:True;u.autosave=lambda:None
u.saves.timeout.disconnect()
u.autosave=lambda:None
u.show()
u.output.resize(1200,675);u.output.show()
u.edit_mode='Mesh'
p=u.p
p.mesh_on=True;p.mesh_points[1]=[.5,-.10];p.mesh_points[7]=[.5,1.08]
p.masks_on=True;p.masks=[dict(points=[[.66,.25],[.80,.29],[.76,.46],[.63,.40]],enabled=True,invert=False,feather=36)]
u.sync();u.tick()
try:
    until(lambda:not u.preview.rendered.isNull() and not u.output.rendered.isNull())
    assert u.preview.rendered_source[1] and u.output.rendered_source[1]
    old=copy.deepcopy(p.mesh_offset)
    a=u.preview.area().center()+QPointF(26,22)
    drag(u.preview,a,a+QPointF(24,16))
    assert p.mesh_offset!=old
    rev=u.geo_revision
    until(lambda:all(not v.in_flight and v.request_key[1][-1]==rev for v in (u.preview,u.output)))
    u.history(False);assert p.mesh_offset==old

    # Synthetic frames like those delivered by QVideoSink. A burst must display the most recent.
    u.info=dict(w=1920,h=1080,sar=1,cadence=25)
    u.calibration.setCurrentIndex(0)
    im=QImage(1920,1080,QImage.Format.Format_RGB888)
    for n in range(10):
        im.fill(0x102030+n*0x0b0000)
        u.frame(QVideoFrame(im))
    assert u.frame_timer.isActive()
    until(lambda:all(not v.in_flight and v.rendered_source and not v.rendered_source[1] for v in (u.preview,u.output)))
    assert u.image.pixelColor(5,5).red()==im.pixelColor(5,5).red()
    assert u.output.rendered.pixelColor(400,200).red()==im.pixelColor(5,5).red()
    cinema=u.output.rendered.cacheKey()
    u.output.update();QTest.qWait(100)
    assert u.output.rendered.cacheKey()==cinema and not u.output.in_flight
    u.calibration.setCurrentText('Grille géométrique')
    im.fill(0x16a034);u.frame(QVideoFrame(im));QTest.qWait(80)
    u.calibration.setCurrentIndex(0)
    until(lambda:u.output.rendered_source and not u.output.rendered_source[1] and not u.output.in_flight)
    assert u.output.rendered.pixelColor(400,200).green()==160

    # Same settings, dimensions and pixels; compare preview kernel to original raster route.
    setup=[];samples=[];warp=Warp(p,1920,1080)
    for fast in (False,True):
        builds=[];draws=[]
        for i in range(8):
            spec=copy.deepcopy(p);spec.mesh_offset=[i*.003,0]
            t=perf_counter();r=Raster(spec,warp.media_rect,960,540,1920,1080,p.preview_filter,preview=fast)
            builds.append((perf_counter()-t)*1000)
        for i in range(40):
            t=perf_counter();result=r.draw(im);draws.append((perf_counter()-t)*1000)
        if not fast:reference=result
        else:assert bytes(reference.constBits())==bytes(result.constBits())
        setup.append(median(builds));samples.append(median(draws))
    print('Direct: two views, latest frame, drag, undo, calibration to video, static cache: OK')
    print(f'Median 960x540 same pixels: geometry {setup[0]:.1f} -> {setup[1]:.1f} ms; image {samples[0]:.2f} -> {samples[1]:.2f} ms')
finally:
    u.close();app.processEvents()
