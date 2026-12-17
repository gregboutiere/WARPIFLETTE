"""Qt integration: the eight simple patterns, identification and the real export buttons."""
import time
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication,QFileDialog,QMessageBox
import warpiflette
from warpiflette import Main
from warp_core import Project
from warp_v1_patterns import IDENTIFICATION,PATTERNS,pattern_image
from warp_png import export_pattern_png

def wait_for(predicate):
    deadline=time.monotonic()+7
    while time.monotonic()<deadline:
        QApplication.processEvents()
        if predicate():return
        time.sleep(.025)
    raise AssertionError('Le rendu ou l’horloge ne répond pas.')

def main():
    app=QApplication([])
    ui=Main();ui.autosave=lambda:None;ui.confirm_leave=lambda:True
    errors=[];ui.fail=lambda msg:errors.append(str(msg))
    ui.show()
    try:
        assert not hasattr(ui,'pattern_btn') and not hasattr(ui,'mire_target')
        assert [ui.calibration.itemText(i) for i in range(ui.calibration.count())]==['Média',*PATTERNS]
        assert len(PATTERNS)==8
        assert not ui.mire_name.isVisible()
        ui.p.width,ui.p.height=320,180
        ui.p.export_pick=replace(ui.p.export_pick,resolution='custom',width=480,height=320)
        ui.apply_quad([[.1,.1],[.9,.1],[.9,.9],[.1,.9]])
        ui.sync()
        ui.calibration.setCurrentText(IDENTIFICATION)
        assert ui.mire_name.isVisible() and ui.mire_timer.isActive()
        key=ui.mire_clock
        ui.mire_name.setText('Test SaSA 27')
        ui.pattern_preview()
        assert ui.grid_key[3]=='Test SaSA 27' and ui.grid_key[4]==(480,320)
        wait_for(lambda:ui.mire_clock!=key)
        a=pattern_image(480,320,IDENTIFICATION,title='Premier',output_size=(480,320),clock='17:01:00')
        b=pattern_image(480,320,IDENTIFICATION,title='Deuxieme',output_size=(480,320),clock='17:01:00')
        c=pattern_image(480,320,IDENTIFICATION,title='Deuxieme',output_size=(480,320),clock='17:01:11')
        assert a!=b and b!=c, 'Nom et horodatage doivent changer les pixels'
        with TemporaryDirectory() as d:
            root=Path(d)
            for i,kind in enumerate(PATTERNS):
                ui.calibration.setCurrentText(kind)
                assert ui.bake.text()=='Exporter PNG' and ui.camera.isEnabled()
                dst=root/f'mire-{i}.png'
                with patch.object(warpiflette,'confirm_export_plan',return_value=True), patch.object(warpiflette,'show_export_report'), patch.object(QFileDialog,'getSaveFileName',return_value=(str(dst),'PNG')):
                    (ui.camera if i==0 else ui.bake).click()
                    wait_for(lambda:ui.busy is None)
                assert not errors,errors
                assert dst.is_file()
                im=QImage(str(dst))
                assert (im.width(),im.height())==(480,320)
                if kind=='Fond blanc':
                    assert im.pixelColor(240,160).name()=='#ffffff'
                    assert im.pixelColor(4,4).name()=='#000000', 'Quad et bandes au ratio de sortie'
            ui.calibration.setCurrentIndex(0)
            assert not ui.mire_name.isVisible() and not ui.mire_timer.isActive()
            assert ui.bake.text()=='Exporter MP4'
            assert not ui.p.media,'Exporter une mire ne doit pas remplacer le média chargé'
    finally:
        ui.close()
    print('Huit mires : horloge locale, texte visible, PNG mappés 480x320, retour au média : OK.')

if __name__=='__main__':main()
