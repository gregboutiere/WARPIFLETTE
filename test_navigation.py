"""Navigation tests through Qt mouse/keyboard events; no NVENC."""
import copy
from time import perf_counter,sleep
from PySide6.QtCore import QPointF,QPoint,Qt
from PySide6.QtGui import QImage,QWheelEvent
from PySide6.QtMultimedia import QVideoFrame
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from warpiflette import Main
from test_v03 import drag

app=QApplication([])
ui=Main();ui.confirm_leave=lambda:True;ui.autosave=lambda:None;ui.autosave=lambda:None
ui.show();ui.output.show();app.processEvents()
v=ui.preview
left=Qt.MouseButton.LeftButton
middle=Qt.MouseButton.MiddleButton
space=Qt.Key.Key_Space

def wheel(step,at):
    event=QWheelEvent(at,v.mapToGlobal(at.toPoint()),QPoint(),QPoint(0,120*step),
                      Qt.MouseButton.NoButton,Qt.KeyboardModifier.NoModifier,
                      Qt.ScrollPhase.NoScrollPhase,False)
    QApplication.sendEvent(v,event)

def norm(pt):
    a=v.area()
    return QPointF((pt.x()-a.x())/a.width(),(pt.y()-a.y())/a.height())

def near(a,b):
    return (a-b).manhattanLength()<1e-7

def wait(pred):
    end=perf_counter()+4
    while perf_counter()<end:
        app.processEvents()
        if pred():return
        sleep(.009)
    assert pred()

try:
    before=copy.deepcopy(ui.p)
    output=ui.output.area()
    initial=ui.output.grab().toImage()
    at=v.area().center()+QPointF(40,-33)
    fixed=norm(at)
    wheel(2,at)
    assert near(norm(at),fixed)
    assert ui.view_zoom.text().endswith(' %')
    wheel(60,at);assert v.view_layout()[1]==16 and ui.view_zoom.text()=='1600 %'
    wheel(-60,at);assert v.view_layout()[1]==.05 and ui.view_zoom.text()=='5 %'
    ui.view_buttons[None].click()
    assert abs(v.area().width()*v.devicePixelRatioF()-ui.p.width)<1e-6
    ui.view_buttons['canvas'].click()
    center=v.area().center();from_pt=center.toPoint();to_pt=from_pt+QPoint(36,-27)
    QTest.mousePress(v,middle,pos=from_pt);QTest.mouseMove(v,to_pt);QTest.mouseRelease(v,middle,pos=to_pt)
    assert near(v.area().center(),center+QPointF(36,-27))
    taps=[];ui.toggle=lambda:taps.append(1)
    QTest.keyClick(v,space);assert taps==[1]
    center=v.area().center();from_pt=center.toPoint();to_pt=from_pt+QPoint(-30,19)
    QTest.keyPress(v,space);QTest.mousePress(v,left,pos=from_pt)
    QTest.mouseMove(v,to_pt);QTest.mouseRelease(v,left,pos=to_pt);QTest.keyRelease(v,space)
    assert near(v.area().center(),center+QPointF(-30,19)) and taps==[1]
    app.processEvents()
    assert ui.p==before and not ui.undo and ui.output.area()==output
    assert ui.output.grab().toImage()==initial

    # An out-of-canvas quad corner, mesh point, and mask vertex remain draggable.
    ui.p.quad=[[-.32,-.22],[.9,0.],[1.,1.],[0.,1.]]
    ui.tick();ui.view_buttons['objects'].click()
    handle=v.pts()[0];assert v.rect().contains(handle.toPoint()) and not v.area().contains(handle)
    drag(v,handle,handle+QPointF(11,7))
    assert ui.p.quad[0][0]>-.32 and ui.p.quad[0][1]>-.22
    ui.history(False);assert ui.p.quad[0]==[-.32,-.22]
    ui.p.quad=[[0.,0.],[1.,0.],[1.,1.],[0.,1.]]
    ui.p.mesh_on=True;ui.p.mesh_offset=[-.36,0]
    ui.edit_mode='Mesh';ui.tick();ui.view_buttons['objects'].click()
    handle=v.pts()[0];assert v.rect().contains(handle.toPoint()) and not v.area().contains(handle)
    drag(v,handle,handle+QPointF(8,5));assert ui.p.mesh_points[0]!=[0.,0.]
    ui.p.masks=[dict(points=[[1.15,.22],[1.45,.22],[1.45,.52],[1.15,.52]],enabled=True,invert=False,feather=0)]
    ui.p.masks_on=True;ui.edit_mode='Masques';ui.tick();ui.view_buttons['objects'].click()
    handle=QPointF(*v.screen_masks(v.area())[0][0])
    assert v.rect().contains(handle.toPoint()) and not v.area().contains(handle)
    drag(v,handle,handle+QPointF(8,6));assert ui.p.masks[0]['points'][0]!=[1.15,.22]

    # Send moving synthetic frames via the same sink callback during editor navigation.
    ui.info=dict(w=640,h=360,sar=1,cadence=25)
    ui.calibration.setCurrentIndex(0)
    im=QImage(640,360,QImage.Format.Format_RGB888)
    for k in range(10):
        im.fill(0x102030+k*0x010000)
        ui.frame(QVideoFrame(im));wheel(1 if k%2==0 else -1,at)
        app.processEvents();sleep(.008)
    wait(lambda: v.rendered_source and not v.rendered_source[1] and not v.in_flight)
    assert ui.image.pixelColor(5,5)==im.pixelColor(5,5)
    assert ui.output.area()==output
    print('Zoom pointeur, bornes, vraie echelle, deux pans, lecture, points Quad/Mesh/Masque hors canevas et projection isolee : OK')
finally:
    ui.close();app.processEvents()
