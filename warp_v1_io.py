"""Media replacement and recoverable project sessions for WARPIFLETTE."""
from copy import deepcopy
from fractions import Fraction
from pathlib import Path, PureWindowsPath
import math
import os
import subprocess
import tempfile

from PySide6.QtCore import QStandardPaths, QUrl
from PySide6.QtGui import QImage, QImageReader
from PySide6.QtWidgets import QFileDialog, QInputDialog, QMessageBox
from warp_core import Project, MODES, NO_WINDOW, ff, media_info

STILL_SUFFIXES = {'.png', '.jpeg', '.jpg', '.tiff', '.tif', '.bmp', '.webp'}
MEDIA_FILTER = ('Médias (*.mp4 *.mov *.mkv *.avi *.webm *.mts *.m2ts *.ts *.mxf '
                '*.png *.jpg *.jpeg *.tif *.tiff *.bmp *.webp);;Tous les fichiers (*)')

def is_still(path):
    return Path(path).suffix.lower() in STILL_SUFFIXES

def read_still(path):
    source = Path(path).resolve(strict=True)
    reader = QImageReader(str(source))
    reader.setAutoTransform(True)
    size = reader.size()
    if size.isValid() and (max(size.width(), size.height()) > 16384 or size.width()*size.height() > 50_000_000):
        raise ValueError('Image trop grande : maximum 50 mégapixels et 16 384 pixels par côté.')
    image = reader.read()
    if image.isNull():
        info = media_info(source)
        w,h = info['w'],info['h']
        if not (0 < w <= 16384 and 0 < h <= 16384 and w*h <= 50_000_000):
            raise ValueError('Image trop grande : maximum 50 mégapixels et 16 384 pixels par côté.')
        p = subprocess.run([ff('ffmpeg'),'-hide_banner','-nostdin','-v','error',
                            '-threads','2','-i',str(source),'-map',f"0:{info['v']['index']}",
                            '-an','-sn','-dn','-frames:v','1','-pix_fmt','rgb24',
                            '-threads','2','-f','rawvideo','pipe:1'],
                           capture_output=True, timeout=30, creationflags=NO_WINDOW)
        if p.returncode or len(p.stdout) != w*h*3:
            raise ValueError('Image illisible ou variante du format non prise en charge.')
        image = QImage(p.stdout,w,h,w*3,QImage.Format.Format_RGB888).copy()
    if image.isNull():
        raise ValueError('Image illisible.')
    if image.hasAlphaChannel():
        # Projector and PNG export target a black background, as for video.
        from PySide6.QtGui import QPainter
        opaque = QImage(image.size(),QImage.Format.Format_RGB888)
        opaque.fill(0)
        painter = QPainter(opaque)
        try:
            painter.drawImage(0,0,image)
        finally:
            painter.end()
        return opaque
    return image.convertToFormat(QImage.Format.Format_RGB888)

def load_media(path):
    if not is_still(path):
        return media_info(path), QImage()
    img = read_still(path)
    fps = Fraction(25)
    info = dict(still=True,v={'codec_name':Path(path).suffix[1:].upper(),'nb_frames':'1'},
                w=img.width(),h=img.height(),sar=Fraction(1),fps=fps,nominal=fps,cadence=fps,
                duration=1/25,audio=[],start=0,format_start=0,rotation=0)
    return info,img

def locate_media(stored, project_path):
    """Resolve relative locators beside the project, never from the launcher cwd."""
    native=Path(stored)
    win=PureWindowsPath(stored)
    folder=Path(project_path).resolve().parent
    if native.is_absolute() and native.is_file():
        return native.resolve(),False
    if not native.is_absolute() and not win.drive and not win.root:
        for relative in (native,Path(*win.parts)):
            if (folder/relative).is_file():
                return (folder/relative).resolve(),False
    # Open a portable copy of a project that used an absolute path on another OS.
    name=win.name if win.drive or win.root or '\\' in stored else native.name
    if name and (folder/name).is_file():
        return (folder/name).resolve(),True
    return None,True

def portable_project(project, path):
    if not project.media:
        return project
    source=Path(project.media).resolve()
    try:
        local=source.relative_to(Path(path).resolve().parent)
    except ValueError:
        return project
    snapshot=deepcopy(project)
    snapshot.media=local.as_posix()
    return snapshot

def atomic_save(project,path):
    path = Path(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp = tempfile.mkstemp(prefix='.warp-projet-', suffix='.json',dir=path.parent)
    os.close(fd)
    tmp = Path(tmp)
    try:
        # Project.save also validates; its own .part stays adjacent to this unique path.
        project.save(tmp)
        with tmp.open('rb+') as staged:
            os.fsync(staged.fileno())
        os.replace(tmp,path)
    finally:
        tmp.unlink(missing_ok=True)
        tmp.with_name(tmp.name+'.part').unlink(missing_ok=True)

class ProjectIO:
    def init_project_io(self):
        self._saved_project = deepcopy(self.p)
        base = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.GenericDataLocation)
        self.recovery_path = Path(base)/'WARPIFLETTE'/'Recovery'/'reprise.warpiflette'
        self._recovery_signature = None

    def project_dirty(self):
        return self.p != self._saved_project

    def _mark_clean(self):
        self._saved_project = deepcopy(self.p)

    def autosave(self):
        if not self.project_dirty():
            if self._recovery_signature is not None:
                self.finish_project_io()
            return
        try:
            atomic_save(self.p,self.recovery_path)
            stat = self.recovery_path.stat()
            self._recovery_signature = stat.st_mtime_ns,stat.st_size
        except (OSError,ValueError) as e:
            self.statusBar().showMessage(f'Reprise automatique non enregistrée : {e}',7000)

    def finish_project_io(self):
        self.saves.stop()
        try:
            stat = self.recovery_path.stat()
            if self._recovery_signature == (stat.st_mtime_ns,stat.st_size):
                self.recovery_path.unlink()
        except OSError:
            pass
        self._recovery_signature = None

    def confirm_leave(self):
        if not self.project_dirty():
            return True
        buttons = QMessageBox.StandardButton
        decision = QMessageBox.question(self,'Projet non enregistré',
                    'Enregistrer les modifications du projet ?',buttons.Save|buttons.Discard|buttons.Cancel,buttons.Cancel)
        if decision == buttons.Save:
            return self.save()
        return decision == buttons.Discard

    def offer_recovery(self):
        if not self.recovery_path.is_file():
            return
        buttons = QMessageBox.StandardButton
        box = QMessageBox(self)
        box.setWindowTitle('Récupération WARPIFLETTE')
        box.setText('Une sauvegarde automatique est disponible. Elle ne modifie pas le projet original.')
        restore = box.addButton('Récupérer',QMessageBox.ButtonRole.AcceptRole)
        dismiss = box.addButton('Supprimer la reprise',QMessageBox.ButtonRole.DestructiveRole)
        box.addButton(buttons.Cancel)
        box.exec()
        try:
            if box.clickedButton() is restore:
                stat = self.recovery_path.stat()
                if self._load_project(self.recovery_path,recovery=True):
                    self._recovery_signature = stat.st_mtime_ns,stat.st_size
            elif box.clickedButton() is dismiss:
                self.recovery_path.unlink(missing_ok=True)
        except (OSError,ValueError,RuntimeError,TypeError,subprocess.SubprocessError) as e:
            self.fail(e)

    def sync_still_transport(self,still):
        for name in ('play','prev_frame','next_frame','mute_btn','volume','loop_btn','range_loop',
                     'in_btn','out_btn','all_btn','timecode','timeline','export_scope'):
            getattr(self,name).setEnabled(not still)
        if still:
            self.rate_label.setText('Image fixe')
            self.range_times.setText('1 image')

    def set_media(self,path,loaded=None,mode=None):
        info,still = load_media(path) if loaded is None else loaded
        resolved = str(Path(path).resolve(strict=True))
        self.info = None
        self.player.stop()
        self.player.setSource(QUrl())
        if Path(self.p.media).resolve()!=Path(resolved):
            self.p.in_frame=0
            self.p.out_frame=None
        if mode is not None:
            self.p.mode=mode
        self.p.media=resolved
        self.info=info
        self.clear_frames()
        if info.get('still'):
            self.p.in_frame=0
            self.p.out_frame=None
            self.image=still
        elif info['audio'] and self.p.audio>=len(info['audio']):
            self.p.audio=0
            self.statusBar().showMessage('Piste audio précédente absente : première piste sélectionnée.',4500)
        self.reset_transport()
        self.populate_tracks()
        self.calibration.setCurrentIndex(0)
        if not info.get('still'):
            self.player.setSource(QUrl.fromLocalFile(resolved))
            self.player.play()
            self.player.setActiveAudioTrack(self.p.audio if self.p.audio<len(info['audio']) else -1)
        if hasattr(self,'sync_still_transport'):
            self.sync_still_transport(bool(info.get('still')))
        title = Path(resolved).name
        if info.get('still'):
            self.media.setText(f"{title}\n{info['w']} × {info['h']} · Image fixe")
        else:
            ms=int(info['duration']*1000); sec=ms//1000
            duration=f'{sec//3600:02}:{sec//60%60:02}:{sec%60:02}.{ms%1000:03}'
            self.media.setText(f"{title}\n{info['w']} × {info['h']} · {float(info['fps']):.3f} i/s · {info['v']['codec_name']}\n"
                               f"{duration} · {len(info['audio'])} piste(s) audio")
        self.sync()
        self.tick()

    def import_video(self):
        path,_ = QFileDialog.getOpenFileName(self,'Importer ou remplacer le média','',MEDIA_FILTER)
        if not path:
            return
        try:
            loaded=load_media(path)
            old=self.info or {'w':self.p.width,'h':self.p.height,'sar':1}
            before=Fraction(old['w'])*old['sar']/old['h']
            now=Fraction(loaded[0]['w'])*loaded[0]['sar']/loaded[0]['h']
            mode=None
            if not math.isclose(before,now,rel_tol=.005):
                modes=list(MODES)
                mode,ok=QInputDialog.getItem(self,'Adapter le nouveau média',
                   'Les proportions diffèrent. Comment adapter le média au canevas ? La calibration ne changera pas.',
                   modes,modes.index(self.p.mode),False)
                if not ok:
                    return
            self.set_media(path,loaded,mode)
        except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as e:
            self.fail(e)

    def new(self,ask=True):
        if ask and not self.confirm_leave():
            return False
        self.finish_project_io()
        self.info=None
        self.player.stop()
        self.player.setSource(QUrl())
        self.current_project=None
        self.clear_frames()
        self.p=Project()
        self.edit_mode='Quad'
        self.surface_selection=None
        self.undo.clear()
        self.redo.clear()
        self.reset_transport()
        if hasattr(self,'sync_still_transport'):
            self.sync_still_transport(False)
        self.preview.fit_view('canvas')
        self.media.setText('Aucun média')
        self.calibration.setCurrentIndex(0)
        self.populate_tracks()
        self.sync()
        self._mark_clean()
        self.tick()
        return True

    def _load_project(self,path,recovery=False):
        p=Project.load(path)
        location_before=p.media
        relocated=False
        if p.media:
            portable,relocated=locate_media(p.media,path)
            if portable:
                p.media=str(portable)
            else:
                p.media,_=QFileDialog.getOpenFileName(self,'Relocaliser le média manquant',
                    str(Path(path).parent),MEDIA_FILTER)
                if not p.media:
                    return False
        loaded=load_media(p.media) if p.media else None
        self.new(ask=False)
        self.p=p
        self.current_project=None if recovery else str(path)
        self.sync()
        if p.media:
            self.set_media(p.media,loaded)
        if not recovery:
            self._mark_clean()
            if relocated and p.media != location_before:
                self._saved_project.media=location_before
                self.saves.start(700)
        else:
            self.tick()
        return True

    def open_project(self):
        path,_=QFileDialog.getOpenFileName(self,'Ouvrir un projet','','Projet WARPIFLETTE (*.warpiflette)')
        if not path or not self.confirm_leave():
            return
        try:
            self._load_project(path)
        except (OSError,ValueError,RuntimeError,TypeError,subprocess.SubprocessError) as e:
            self.fail(e)

    def save(self):
        path=self.current_project
        if not path:
            path,_=QFileDialog.getSaveFileName(self,'Enregistrer le projet','','Projet WARPIFLETTE (*.warpiflette)')
        if not path:
            return False
        path=str(path)
        if not path.lower().endswith('.warpiflette'):
            path+='.warpiflette'
        try:
            media=Path(self.p.media)
            target=Path(path)
            if self.p.media and (target.resolve()==media.resolve() or
               (target.exists() and media.exists() and target.samefile(media))):
                raise ValueError('Impossible d’écraser le média original.')
            atomic_save(portable_project(self.p,path),path)
            self.current_project=path
            self._mark_clean()
            self.finish_project_io()
            self.statusBar().showMessage('Projet enregistré.',3200)
            return True
        except (OSError,ValueError,RuntimeError) as e:
            self.fail(e)
            return False
