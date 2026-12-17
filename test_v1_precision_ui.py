"""Qt entry-point checks for precision tools, including real input and clean rendering."""
import copy
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from warp_core import Warp
from warpiflette import Main
from test_v03 import drag


def render(p,src):
    image=QImage(160,90,QImage.Format.Format_RGB888)
    Warp(p,src.width(),src.height()).frame(image,src)
    return image


def main():
    app=QApplication([])
    ui=Main()
    ui.autosave=lambda:None
    ui.confirm_leave=lambda:True
    ui.show()
    app.processEvents()
    try:
        # A selected locked vertex cannot be moved with mouse or keyboard; Ctrl+Z
        # undoes its lock, Ctrl+Y restores it, and clicking the checkbox unlocks.
        v=ui.preview
        original=copy.deepcopy(ui.p.quad)
        ui.lock_btn.click()
        assert ui.precision_lock(0)
        start=v.pts()[0]
        drag(v,start,start+QPointF(35,25))
        QTest.keyClick(v,Qt.Key.Key_Right)
        assert ui.p.quad==original
        QTest.keyClick(v,Qt.Key.Key_Z,Qt.KeyboardModifier.ControlModifier)
        assert not ui.precision_lock(0)
        QTest.keyClick(v,Qt.Key.Key_Y,Qt.KeyboardModifier.ControlModifier)
        assert ui.precision_lock(0)
        ui.lock_btn.click()
        QTest.keyClick(v,Qt.Key.Key_Right)
        assert ui.p.quad[0][0]>original[0][0]
        ui.apply_quad([[.07,.08],[.9,.05],[.91,.92],[.05,.9]])
        ui.snap_btn.setChecked(True)
        a=v.area()
        start=v.pts()[0]
        drag(v,start,a.topLeft()+QPointF(4,4))
        assert ui.p.quad[0]==[0,0],ui.p.quad[0]

        # A true content flip survives both the painter and optional mesh renderer.
        src=QImage(160,90,QImage.Format.Format_RGB888)
        for y in range(src.height()):
            for x in range(src.width()):
                src.setPixel(x,y,0xff0000 if x<src.width()//2 else 0x0000ff)
        ui.p.quad=copy.deepcopy(original)
        before=render(ui.p,src)
        assert before.pixelColor(20,40).red()>240
        assert ui.precision_transform('flip_x')
        after=render(ui.p,src)
        assert after.pixelColor(20,40).blue()>240
        assert after.pixelColor(140,40).red()>240
        ui.p.mesh_on=True
        raster=render(ui.p,src)
        assert raster.pixelColor(20,40).blue()>240
        assert raster.pixelColor(140,40).red()>240

        # A locked vertex in a mask must not transfer its identity when a prior vertex is deleted.
        ui.add_mask()
        ui.select_geometry(2)
        ui.lock_btn.click()
        ui.select_geometry(0)
        ui.remove_vertex()
        assert ui.p.point_locks.get('Mask:0')==[1]
        assert ui.p.validate()
        ui.history(False)
        assert ui.p.point_locks.get('Mask:0')==[2]
        print('Precision Qt: drag snap, physical keyboard lock, undo/redo, actual content flip and mask ID passed.')
    finally:
        ui.close()
        app.processEvents()


if __name__=='__main__':main()

