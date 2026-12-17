"""Cross-feature V1 regression, using synthetic/local demo media in Qt offscreen."""
import os,time
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from pathlib import Path
from tempfile import TemporaryDirectory
from fractions import Fraction
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage
from PySide6.QtMultimedia import QMediaPlayer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication,QFileDialog,QMessageBox
import warpiflette
from warpiflette import Main
from warp_png import export_png

def wait_for(predicate,limit=8000):
    for _ in range(limit//20):
        if predicate():return
        QApplication.processEvents();time.sleep(.02)
    assert predicate(), 'Délai dépassé'

def bg(ui):
    p=ui.output.grab().toImage()
    return p.pixelColor(p.width()//2,p.height()//2).name()

def main():
    app=QApplication([])
    ui=Main();ui.show();ui.autosave=lambda:None
    ui.confirm_leave=lambda:True
    ui.fail=lambda msg: (_ for _ in ()).throw(AssertionError(msg))
    warpiflette.show_export_report=lambda *a:None
    warpiflette.confirm_export_plan=lambda *a:True
    ui.output.setGeometry(0,0,480,320);ui.output.show()
    try:
        # Pattern output always respects deformed Quad in the simplified interface.
        ui.apply_quad([[.2,.2],[.8,.2],[.8,.8],[.2,.8]])
        ui.calibration.setCurrentText('Fond blanc')
        QTest.qWait(80)
        mapped=ui.output.grab().toImage()
        assert mapped.pixelColor(3,3).name()=='#000000' and bg(ui)=='#ffffff'
        # B works while the clean projector window owns focus.
        QTest.keyClick(ui.output,Qt.Key.Key_B)
        assert ui.blackout_btn.isChecked() and bg(ui)=='#000000'
        QTest.keyClick(ui.output,Qt.Key.Key_B)
        assert not ui.blackout_btn.isChecked() and bg(ui)=='#ffffff'
        ui.audio.setMuted(True)
        ui.set_media(Path(__file__).with_name('demo')/'Mire-son-ProRes.mov')
        wait_for(lambda:ui.player.playbackState()==QMediaPlayer.PlaybackState.PlayingState and ui.player.position()>100)
        t=ui.player.position()
        QTest.keyClick(ui.output,Qt.Key.Key_B)
        assert bg(ui)=='#000000'
        wait_for(lambda:ui.player.position()>t+150)
        assert ui.player.playbackState()==QMediaPlayer.PlaybackState.PlayingState
        # Same original image and same lossless bytes regardless of live projector state.
        with TemporaryDirectory() as d:
            root=Path(d);source=root/'source.png'
            frame=QImage(160,96,QImage.Format.Format_RGB888);frame.fill(0xff9a4810);assert frame.save(str(source))
            ui.set_media(source);ui.recovery_path=root/'recovery.warpiflette'
            ui.p.width,ui.p.height=160,96
            ui.set_grade('gamma',22);ui.set_grade('temperature',30)
            ui.p.export_pick=ui.p.export_pick.__class__(resolution='canvas')
            ui.sync()
            src_before=source.read_bytes()
            a=root/'a.png';b=root/'b.png'
            assert ui.blackout_btn.isChecked()
            export_png(ui.p,a,Fraction(0)); ui.blackout_btn.click()
            assert not ui.blackout_btn.isChecked()
            export_png(ui.p,b,Fraction(0))
            assert a.read_bytes()==b.read_bytes() and source.read_bytes()==src_before
            # Existing destination retained when refused, replaced after explicit confirmation.
            b.write_bytes(b'old file to protect')
            original_dialog=QFileDialog.getSaveFileName
            original_ask=QMessageBox.question
            try:
                QFileDialog.getSaveFileName=lambda *a,**kw:(str(b),'PNG')
                QMessageBox.question=lambda *a,**kw:QMessageBox.StandardButton.No
                ui.start_export();assert ui.busy is None and b.read_bytes()==b'old file to protect'
                QMessageBox.question=lambda *a,**kw:QMessageBox.StandardButton.Yes
                ui.start_export();wait_for(lambda:ui.busy is None)
                assert a.read_bytes()==b.read_bytes()
            finally:
                QFileDialog.getSaveFileName=original_dialog;QMessageBox.question=original_ask
    finally:
        ui.close();app.processEvents()
    print('V1 : mires et sortie propre, lecture pendant Blackout, PNG inchangé, protection de l’écrasement : OK.')

if __name__=='__main__':main()
