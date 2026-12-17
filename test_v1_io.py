"""Source replacement, still decoding/export and project recovery regression."""
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch
import subprocess
import tempfile

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication,QFileDialog,QInputDialog,QMessageBox
from warp_core import Project, ff
from warp_png import export_png
from warp_v1_io import ProjectIO, atomic_save, load_media, read_still

app=QApplication.instance() or QApplication([])
def digest(path):
    return sha256(path.read_bytes()).digest()

def main():
    with tempfile.TemporaryDirectory() as d:
        folder=Path(d)
        source=folder/'image original.png'
        image=QImage(120,72,QImage.Format.Format_RGB888)
        image.fill(Qt.GlobalColor.red);assert image.save(str(source))
        files=[source]
        for ext in ('jpg','tiff','bmp','webp'):
            still=folder/f'image.{ext}'
            if ext == 'webp':
                # WebP is an input format, not a required FFmpeg export encoder.
                # Make an independent file that exercises Qt/FFmpeg WebP decoding.
                import cv2
                import numpy as np
                rgb = np.zeros((72, 120, 3), dtype=np.uint8)
                rgb[:, :, 2] = 255  # OpenCV stores color as BGR.
                ok, fixture = cv2.imencode('.webp', rgb, [cv2.IMWRITE_WEBP_QUALITY, 101])
                assert ok
                still.write_bytes(fixture.tobytes())
                assert still.read_bytes()[:4] == b'RIFF' and still.read_bytes()[8:12] == b'WEBP'
            else:
                subprocess.run([ff('ffmpeg'),'-hide_banner','-v','error','-i',str(source),
                                '-frames:v','1','-threads','2',str(still)],check=True)
            files.append(still)
        hashes={f:digest(f) for f in files}
        p=Project(media=str(source),width=160,height=96,
                  quad=[[.05,.05],[.95,.05],[.9,.95],[.10,.95]],
                  masks_on=True,masks=[dict(points=[[.35,.35],[.65,.35],[.65,.65],[.35,.65]],
                                            enabled=True,invert=False,feather=0)])
        for f in files:
            meta,still=load_media(f)
            assert meta['still'] and (meta['w'],meta['h'])==(120,72)
            assert still.pixelColor(0,0).red()>225
            path=folder/f'render{f.suffix}.png'
            assert export_png(replace(p,media=str(f)),path,0)['format']=='PNG'
            im=QImage(str(path))
            assert (im.width(),im.height())==(160,96)
            assert im.pixelColor(80,48).red()<20 and im.pixelColor(35,48).red()>225
        assert all(digest(f)==h for f,h in hashes.items())
        revision=folder/'projet.warpiflette'
        atomic_save(p,revision);assert p==Project.load(revision)
        if '--ui' in __import__('sys').argv:
            from warpiflette import Main
            assert issubclass(Main,ProjectIO)
            ui=Main()
            try:
                ui.recovery_path=folder/'reprise.warpiflette'
                ui.p=p
                previous=ui.geometry_state()
                settings=ui.p.export_pick
                with patch.object(QFileDialog,'getOpenFileName',return_value=(str(files[1]),'')), \
                     patch.object(QInputDialog,'getItem',return_value=('Remplir',True)):
                    ui.p.width,ui.p.height=160,100 # Force the ratio adaptation dialog.
                    ui.import_video()
                assert Path(ui.p.media).resolve()==files[1].resolve() and ui.p.mode=='Remplir'
                assert all(ui.geometry_state()[k]==previous[k] for k in ('quad','mesh_n','mesh_points','masks'))
                assert (ui.p.width,ui.p.height)==(160,100) and ui.p.export_pick==settings
                assert ui.still_format() and ui.timeline.total==1 and not ui.play.isEnabled()
                assert ui.project_dirty()
                ui.autosave()
                assert Project.load(ui.recovery_path)==ui.p
                with patch.object(QMessageBox,'question',return_value=QMessageBox.StandardButton.Cancel):
                    assert ui.new() is False and Path(ui.p.media).resolve()==files[1].resolve()
                with patch.object(QMessageBox,'question',return_value=QMessageBox.StandardButton.Save), \
                     patch.object(QFileDialog,'getSaveFileName',return_value=(str(revision),'')):
                    assert ui.confirm_leave() and not ui.project_dirty()
                assert not ui.recovery_path.exists()
                # Move the source: opening the existing project must offer relocation without erasing mapping.
                relocated=folder/'image relocalisee.jpg';files[1].rename(relocated)
                with patch.object(QFileDialog,'getOpenFileName',return_value=(str(relocated),'')):
                    assert ui._load_project(revision)
                assert Path(ui.p.media).resolve()==relocated.resolve() and ui.project_dirty()
                assert ui.p.quad==p.quad and ui.p.masks==p.masks
                # Recover without taking ownership of the original project path.
                ui.autosave()
                assert ui._load_project(ui.recovery_path,recovery=True)
                assert ui.current_project is None and Path(ui.p.media).resolve()==relocated.resolve()
            finally:
                ui._mark_clean()
                ui.close()
    print('5 formats image, rendu PNG mappé et sauvegarde atomique : OK')

if __name__=='__main__':
    main()
