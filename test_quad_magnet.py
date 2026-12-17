"""Quad magnet geometry and actual editor interaction."""
import copy
from PySide6.QtCore import QPointF,Qt
from PySide6.QtGui import QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from warp_v1_precision import quad_snap
from warpiflette import Main

def test_detection():
    for scale in (.05,.25,1,16):
        for dpr in (1,1.25,2):
            w,h=1920*scale/dpr,1080*scale/dpr
            for x,y in ((0,0),(1,0),(1,1),(0,1)):
                sx=1 if x else -1
                sy=1 if y else -1
                assert quad_snap(x+sx*6/(w*dpr),y+sy*8/(h*dpr),w,h,dpr)==(x,y,('corner',x,y))
                assert quad_snap(x+sx*8/(w*dpr),y+sy*8/(h*dpr),w,h,dpr)[2] is None
            assert quad_snap(10/(w*dpr),.4,w,h,dpr)[2]==('x',0,.4)
            assert quad_snap(10.2/(w*dpr),.4,w,h,dpr)[2] is None
            assert quad_snap(.4,10/(h*dpr),w,h,dpr)[2]==('y',.4,0)
            assert quad_snap(.4,10.2/(h*dpr),w,h,dpr)[2] is None
            assert quad_snap(8/(w*dpr),8/(h*dpr),w,h,dpr)[2][0] in ('x','y')

def test_editor():
    app=QApplication([])
    ui=Main();ui.autosave=lambda:None;ui.confirm_leave=lambda:True
    ui.resize(1320,820);ui.show();app.processEvents()
    v=ui.preview; origin=[[.12,.13],[.87,.13],[.87,.87],[.12,.87]]
    left=Qt.MouseButton.LeftButton
    try:
        assert ui.quad_magnet.isChecked() and ui.quad_magnet.property('glyph')=='magnet'
        for zoom in (.18,.26):
            v.nav_view.fit=None;v.nav_view.zoom=zoom;v.update_view()
            for i,(x,y) in enumerate(((0,0),(1,0),(1,1),(0,1))):
                ui.apply_quad(copy.deepcopy(origin),undo=False)
                a=v.area()
                at=a.topLeft()+QPointF(x*a.width(),y*a.height())
                near=at+QPointF(5 if x==0 else -5,5 if y==0 else -5)
                QTest.mousePress(v,left,pos=v.pts()[i].toPoint())
                QTest.mouseMove(v,near.toPoint(),20)
                assert ui.p.quad[i]==[x,y] and v.snap_guide==('corner',x,y),(zoom,i,ui.p.quad)
                QTest.mouseRelease(v,left,pos=near.toPoint())
                assert v.snap_guide is None
        a=v.area();t=a.topLeft()+QPointF(6,a.height()*.28)
        ui.apply_quad(copy.deepcopy(origin),undo=False)
        QTest.mousePress(v,left,pos=v.pts()[0].toPoint())
        QTest.mouseMove(v,t.toPoint(),20)
        assert v.snap_guide[0]=='x' and ui.p.quad[0][0]==0
        pic=v.grab().toImage()
        pp=(a.topLeft()+QPointF(0,a.height()*.52)).toPoint()
        assert any(pic.pixelColor(pp.x()+dx,pp.y())==QColor('#61e8da') for dx in (-1,0,1))
        clean=ui.output.grab().toImage()
        v.snap_guide=None
        assert ui.output.grab().toImage()==clean
        QTest.keyPress(v,Qt.Key.Key_Alt)
        assert v.snap_guide is None and ui.p.quad[0][0]!=0
        QTest.keyRelease(v,Qt.Key.Key_Alt)
        assert ui.p.quad[0][0]==0 and v.snap_guide[0]=='x'
        outside=a.topLeft()+QPointF(-24,-27)
        QTest.mouseMove(v,outside.toPoint(),20)
        assert all(c<0 for c in ui.p.quad[0]) and v.snap_guide is None
        QTest.mouseRelease(v,left,pos=outside.toPoint())
        ui.history(False);assert ui.p.quad==origin
        ui.quad_magnet.click()
        QTest.mousePress(v,left,pos=v.pts()[0].toPoint())
        near=a.topLeft()+QPointF(5,5)
        QTest.mouseMove(v,near.toPoint(),20)
        assert ui.p.quad[0]!=[0,0] and v.snap_guide is None
        QTest.mouseRelease(v,left,pos=near.toPoint())
    finally:ui.close()
if __name__=='__main__':
    test_detection()
    test_editor()
    print('Quad magnet: physical threshold, all corners, edge guide, Alt, free exterior, no projector overlay, undo and toggle OK.')
