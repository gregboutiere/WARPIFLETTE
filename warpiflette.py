
"""WARPIFLETTE desktop console."""
import sys, copy, threading, time, os, tempfile
from fractions import Fraction
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from PySide6.QtCore import Qt, QPointF, QRectF, QUrl, Signal, QObject, QTimer, QEvent, Slot
from PySide6.QtGui import QImage, QPainter, QColor, QPen, QShortcut, QKeySequence, QCursor, QTransform
from PySide6.QtMultimedia import QMediaPlayer, QAudioOutput, QVideoSink, QVideoFrame
from PySide6.QtWidgets import (QApplication,QWidget,QMainWindow,QVBoxLayout,QHBoxLayout,QFormLayout,
    QPushButton,QLabel,QFileDialog,QComboBox,QSpinBox,QDoubleSpinBox,QSlider,QMessageBox,
    QProgressBar,QLineEdit,QGroupBox,QTabWidget,QScrollArea)
from warp_controls import AdvancedControls
from warp_realtime import RasterLane
from warp_v1_ui import ShowControls
from warp_v1_precision import PrecisionControls,quad_snap
from warp_v1_io import ProjectIO
from warp_v1_patterns import GRID,IDENTIFICATION,PATTERNS,pattern_image
from warp_quality import export_plan,confirm_export_plan,inspect_export,show_export_report
from warp_view import CanvasView
from warp_timeline import VideoTimeline
from warp_png import export_png,export_pattern_png
from warp_transport_ui import TransportStrip,WrapCommands,group,icon_button,set_glyph
from warp_transport import rate_for,count_for,label,parse,export_span
from warp_export_settings import PROFILES,output_size
from warp_geometry import identity
from warp_mask_edit import inside as inside_surface, hit as hit_mask, handles as mask_handles, transform as transform_mask
from warp_core import Project,Warp,BASE_QUAD,MODES,FPS_CHOICES,valid_quad,media_info,export,nvenc_key,hardware_ready,validate_hardware

AUTO=Path(__file__).with_name('reprise.warpiflette')
PRESETS=[(1280,720),(1920,1080),(1920,1200),(2560,1440),(3840,2160),(4096,2160)]
def tc(ms):
    s=max(0,ms)//1000
    return f'{s//3600:02}:{s//60%60:02}:{s%60:02}.{max(0,ms)%1000:03}'


class Preview(QWidget):
    raster_done=Signal(object,object,str)
    zoom_changed=Signal(float)
    def __init__(self,host,clean=False):
        super().__init__(host if not clean else None)
        self.host=host; self.clean=clean; self.drag=None; self.selected=0; self.rkey=None; self.warp=None;self.last_error=None
        self.nav_view=None if clean else CanvasView()
        self.pan_drag=None;self.space_down=False;self.space_pan=False;self.surface_origin=None
        self.snap_guide=None;self.quad_pointer=None
        self.nav_bounds=None;self.nav_key=None
        self.lane=RasterLane();self.in_flight=False;self.request_key=None
        self.rendered=QImage();self.rendered_source=None
        self.raster_done.connect(self.receive_raster,Qt.ConnectionType.QueuedConnection)
        self.setMinimumSize(320,180)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        if clean:
            self.setWindowTitle('WARPIFLETTE | Projecteur')
            self.setWindowFlags(Qt.WindowType.Window|Qt.WindowType.FramelessWindowHint)
            self.setCursor(Qt.CursorShape.BlankCursor)
    def area(self):
        if not self.clean:return self.view_layout()[0]
        p=self.host.p
        scale=min(self.width()/p.width,self.height()/p.height)
        w,h=p.width*scale,p.height*scale
        return QRectF((self.width()-w)/2,(self.height()-h)/2,w,h)
    def view_layout(self):
        p=self.host.p
        if self.nav_view.fit=='objects' and self.nav_key!=self.host.geo_revision:
            self.nav_bounds=CanvasView.bounds(p,self.host.homography())
            self.nav_key=self.host.geo_revision
        return self.nav_view.layout(self.width(),self.height(),self.devicePixelRatioF(),
                                    QRectF(0,0,p.width,p.height),self.nav_bounds)
    def update_view(self):
        if not self.clean:
            self.zoom_changed.emit(self.view_layout()[1]*100)
            self.update()
    def fit_view(self,mode):
        if self.clean or self.drag or self.pan_drag:return
        self.nav_view.fit=mode
        self.nav_view.zoom=1.
        self.nav_view.center=None
        self.nav_key=None
        self.update_view()
    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.update_view()
    def event(self,event):
        if event.type()==QEvent.Type.DevicePixelRatioChange and getattr(self,'nav_view',None):
            QTimer.singleShot(0,self,self.update_view)
        return super().event(event)
    def wheelEvent(self,event):
        if self.clean:return super().wheelEvent(event)
        event.accept()
        if self.drag or self.pan_drag:return
        delta=event.angleDelta().y()
        steps=delta/120 if delta else event.pixelDelta().y()/60
        if not steps:return
        area,zoom=self.view_layout()
        self.nav_view.wheel(steps,event.position(),area,zoom,self.width(),self.height(),self.devicePixelRatioF())
        self.update_view()
    def pts(self):
        area=self.area()
        return [QPointF(area.x()+p.x()*area.width(),area.y()+p.y()*area.height()) for p in self.host.display_points()]
    def showEvent(self,event):
        super().showEvent(event)
        if self.clean and hasattr(self.host,'project_btn'):self.host.project_btn.setChecked(True)
    def hideEvent(self,event):
        super().hideEvent(event)
        if self.clean and hasattr(self.host,'project_btn'):self.host.project_btn.setChecked(False)
    def paint_image(self,p,im,area,aspect,calibration=False):
        if im.isNull():
            p.fillRect(area,Qt.GlobalColor.black);return
        spec=self.host.p
        scene=(self.host.media_epoch,calibration,aspect,im.width(),im.height(),
               self.host.calibration.currentText() if calibration else None)
        geometry=(scene,self.host.geo_revision)
        if spec.mesh_on or spec.masks_on or spec.preview_aa!=1 or spec.preview_filter!='Bilinéaire' or any(spec.color.values()):
            interactive=self.host.preview.drag is not None
            cap=min(spec.preview_res,720 if self.clean else 480) if interactive else spec.preview_res
            fac=min(p.device().devicePixelRatioF(),cap/max(area.width(),area.height(),1))
            w,h=max(2,round(area.width()*fac)),max(2,round(area.height()*fac))
            request=(scene,geometry,im.cacheKey(),w,h,interactive)
            if not self.in_flight and self.request_key!=request:
                snapshot=copy.deepcopy(spec)
                if calibration:snapshot.mode='Étirer'
                self.request_key=request;self.in_flight=True
                source=QImage(im);lane=self.lane;done=self.raster_done
                def run():
                    try:result,error=lane.render(geometry,snapshot,aspect,source,w,h,interactive),''
                    except Exception as e:result,error=QImage(),str(e)
                    try:done.emit(request,result,error)
                    except RuntimeError:pass  # view closed during this job
                self.host.raster_pool.submit(run)
            if self.rendered_source==scene and not self.rendered.isNull():
                p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform,True)
                p.drawImage(area,self.rendered)
            else:p.fillRect(area,Qt.GlobalColor.black)
            return
        if geometry!=self.rkey:
            snapshot=copy.deepcopy(spec)
            if calibration:snapshot.mode='Étirer'
            self.warp=Warp(snapshot,*aspect);self.rkey=geometry
        self.warp.paint(p,im,area)
        self.last_error=None
    def receive_raster(self,request,result,error):
        self.in_flight=False
        if request[0][0]!=self.host.media_epoch:
            if self.isVisible():self.update()
            return
        if error:
            if error!=self.last_error:self.host.statusBar().showMessage(error,4000)
            self.last_error=error
        else:self.rendered,self.rendered_source,self.last_error=result,request[0],None
        if self.isVisible():self.update()
    def screen_masks(self,area):
        return [[[area.x()+x*area.width(),area.y()+y*area.height()] for x,y in mask['points']]
                for mask in self.host.p.masks]
    def paint_masks(self,p,area):
        polygons=self.screen_masks(area)
        if self.host.edit_mode!='Masques':return
        for i,coords in enumerate(polygons):
            selected=self.host.mask_index==i
            pen=QPen(QColor('#ffa461' if selected else '#b2a1c9'))
            pen.setWidthF(3 if selected and self.host.surface_selection=='Masques' else 2 if selected else 1);p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            points=[QPointF(*q) for q in coords]
            for j,q in enumerate(points):p.drawLine(q,points[(j+1)%len(points)])
            p.drawText(points[0]+QPointF(8,-10),f'Masque {i+1}')
            if selected:
                for j,q in enumerate(points):
                    p.setBrush(QColor('#ffd0a9' if self.host.selected_geometry()==j else '#e97838'))
                    p.drawEllipse(q,5,5)
                for mode,(x,y) in mask_handles(coords).items():
                    r=QRectF(x-7,y-7,14,14);p.setBrush(QColor('#171821'))
                    if mode=='scale':p.drawRect(r)
                    else:p.drawEllipse(r)
    def paintEvent(self,_):
        p=QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing,True)
        p.fillRect(self.rect(),QColor('#000000' if self.clean else '#26262a'))
        if self.clean and self.host.blackout_btn.isChecked():p.end();return
        area=self.area()
        try:
            im=self.host.image
            if self.host.calibration.currentIndex()>0:
                spec=self.host.p;host=self.host
                image=host.pattern_preview()
                self.paint_image(p,image,area,(spec.width,spec.height),True)
            elif self.host.info:
                info=self.host.info
                self.paint_image(p,im,area,(info['w']*float(info['sar']),info['h']))
            else: p.fillRect(area,QColor('#090a0d'))
            if not self.clean:
                p.setPen(QPen(QColor('#777780'),1))
                p.setBrush(Qt.BrushStyle.NoBrush);p.drawRect(area)
            if not self.clean and self.host.edit_mode=='Masques':
                self.paint_masks(p,area)
            elif not self.clean:
                vec=self.pts(); pen=QPen(QColor('#fba35d'));pen.setWidthF(2.6 if self.host.surface_selection==self.host.edit_mode else 1.3);p.setPen(pen)
                if self.host.edit_mode=='Mesh':
                    n=self.host.p.mesh_n
                    for i,q in enumerate(vec):
                        if i%n<n-1:p.drawLine(q,vec[i+1])
                        if i+n<len(vec):p.drawLine(q,vec[i+n])
                else:
                    for i in range(len(vec)):p.drawLine(vec[i],vec[(i+1)%len(vec)])
                for i,q in enumerate(vec):
                    p.setBrush(QColor('#ffd0a9' if self.host.selected_geometry()==i else '#e97838'))
                    p.drawEllipse(q,6,6);p.drawText(q+QPointF(9,13),str(i+1))
                if self.host.edit_mode=="Quad" and self.snap_guide:self.draw_snap_guide(p,area)
        except (ValueError,RuntimeError) as e:
            if str(e)!=self.last_error:self.host.statusBar().showMessage(str(e),4000);self.last_error=str(e)
        finally:p.end()
    def draw_snap_guide(self,p,area):
        kind,x,y=self.snap_guide
        at=area.topLeft()+QPointF(x*area.width(),y*area.height())
        p.save()
        p.setPen(QPen(QColor('#61e8da'),2))
        p.setBrush(Qt.BrushStyle.NoBrush)
        if kind in ('x','corner'):
            p.drawLine(QPointF(at.x(),area.top()),QPointF(at.x(),area.bottom()))
        if kind in ('y','corner'):
            p.drawLine(QPointF(area.left(),at.y()),QPointF(area.right(),at.y()))
        p.drawEllipse(at,9,9)
        p.restore()
    def move_quad_vertex(self,pointer,bypass=False):
        if not self.drag or self.drag[2]!='corner':return
        origin,base,_=self.drag
        a=self.area()
        if a.width()<=0 or a.height()<=0:return
        i=self.selected
        x=base[i][0]+(pointer.x()-origin.x())/a.width()
        y=base[i][1]+(pointer.y()-origin.y())/a.height()
        corners=copy.deepcopy(base)
        corners[i]=[x,y]
        guide=None
        if self.host.quad_magnet.isChecked() and not bypass:
            sx,sy,guide=quad_snap(x,y,a.width(),a.height(),self.devicePixelRatioF(),self.host.snap_btn.isChecked())
            if guide:
                corners[i]=[sx,sy]
                # Don't trap a valid free drag if snapping would collapse or cross this Quad.
                if not valid_quad(corners):corners[i]=[x,y];guide=None
        self.snap_guide=guide if valid_quad(corners) else None
        if corners!=self.host.p.quad:self.host.apply_quad(corners,undo=False)
        self.update()
    def mousePressEvent(self,event):
        if self.clean:return
        button=event.button()
        if (button==Qt.MouseButton.MiddleButton or
            (button==Qt.MouseButton.LeftButton and self.space_down)):
            event.accept()
            if self.drag or self.pan_drag:return
            if button==Qt.MouseButton.LeftButton:self.space_pan=True
            self.setFocus()
            at=event.position()
            area,zoom=self.view_layout()
            center=(QPointF(self.width()*.5,self.height()*.5)-area.topLeft())/(zoom/self.devicePixelRatioF())
            self.pan_drag=(button,at,center,zoom)
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            return
        if button!=Qt.MouseButton.LeftButton or self.pan_drag:return
        self.setFocus()
        pos=event.position()
        if self.host.edit_mode=='Masques':
            polygons=self.screen_masks(self.area())
            selection=hit_mask(polygons,self.host.mask_index,(pos.x(),pos.y()))
            if selection is None:return
            index,kind,point=selection;self.host.mask_index=index
            if point is not None:self.host.point_selection['Masques']=point
            self.host.surface_selection='Masques' if kind!='vertex' else None
            self.host.sync_advanced()
            if (point is not None and self.host.precision_lock(point)) or (kind!='vertex' and self.host.precision_locked_indices()):
                self.update();return
            self.surface_origin=self.host.precision_projected()
            self.host.remember()
            self.drag=(pos,polygons[index],('mask',kind,point,index));self.update();return
        vec=self.pts()
        distances=[(q-pos).manhattanLength() for q in vec]
        if not distances:return
        mode=self.host.edit_mode
        if min(distances)<18:
            self.host.select_geometry(distances.index(min(distances)))
            if self.host.precision_lock(self.host.selected_geometry()):self.update();return
            kind='advanced-point' if mode=='Mesh' else 'corner'
            self.host.remember();self.drag=(pos,copy.deepcopy(self.host.control_points()),kind)
        else:
            if mode=='Mesh':
                n=self.host.p.mesh_n
                perimeter=[*range(n),*range(2*n-1,n*n,n),*range(n*n-2,n*n-n-1,-1),*range(n*(n-2),0,-n)]
                poly=[(vec[i].x(),vec[i].y()) for i in perimeter]
            else:poly=[(q.x(),q.y()) for q in vec]
            if not inside_surface(poly,(pos.x(),pos.y())):return
            self.host.surface_selection=mode
            if self.host.precision_locked_indices():self.update();return
            self.surface_origin=self.host.precision_projected()
            self.host.remember();self.drag=(pos,self.host.surface_base(),('surface',mode))
        self.update()
    def mouseMoveEvent(self,event):
        if self.pan_drag:
            button,origin,center,zoom=self.pan_drag
            self.nav_view.pan(event.position()-origin,center,zoom,self.devicePixelRatioF())
            self.update_view();event.accept();return
        if self.drag is None:return
        if self.nav_view.fit=='objects':
            area,zoom=self.view_layout()
            center=(QPointF(self.width()*.5,self.height()*.5)-area.topLeft())/(zoom/self.devicePixelRatioF())
            # Freeze auto-framing while an object moves: stable mouse-to-canvas conversion.
            self.nav_view.pan(QPointF(),center,zoom,self.devicePixelRatioF())
        pos,quad,mode=self.drag;a=self.area()
        if isinstance(mode,tuple) and mode[0]=='mask':
            _,kind,point,index=mode
            pos2=event.position()
            if index!=self.host.mask_index:return
            poly=transform_mask(quad,kind,(pos.x(),pos.y()),(pos2.x(),pos2.y()),point)
            normalized=[[(x-a.x())/a.width(),(y-a.y())/a.height()] for x,y in poly]
            if kind=='move' and self.surface_origin:
                self.host.precision_drag_origin=self.surface_origin
                dx,dy=self.host.precision_snap_delta((pos2.x()-pos.x())/a.width(),(pos2.y()-pos.y())/a.height())
                normalized=[[x+dx,y+dy] for x,y in self.surface_origin]
            if kind=='vertex':
                unchanged=copy.deepcopy(self.host.control_points())
                unchanged[point]=list(self.host.precision_snap(*normalized[point]));normalized=unchanged
            self.host.apply_control(normalized);return
        dx=(event.position().x()-pos.x())/a.width();dy=(event.position().y()-pos.y())/a.height()
        if isinstance(mode,tuple) and mode[0]=='surface':
            self.host.precision_drag_origin=self.surface_origin
            self.host.shift_surface(mode[1],quad,*self.host.precision_snap_delta(dx,dy));return
        corners=copy.deepcopy(quad)
        if mode.startswith('advanced'):
            t=self.host.homography() if self.host.edit_mode=='Mesh' else QTransform()
            inv=t.inverted()[0]
            for i,(x,y) in enumerate(quad):
                if mode=='advanced-all' or i==self.host.selected_geometry():
                    offset=QPointF(*self.host.p.mesh_offset)
                    pt=t.map(QPointF(x,y))+offset+QPointF(dx,dy)
                    sx,sy=self.host.precision_snap(pt.x(),pt.y())
                    moved=inv.map(QPointF(sx,sy)-offset);corners[i]=[moved.x(),moved.y()]
            self.host.apply_control(corners);return
        if mode=='corner':
            self.quad_pointer=event.position()
            self.move_quad_vertex(self.quad_pointer,bool(event.modifiers()&Qt.KeyboardModifier.AltModifier))
    def mouseReleaseEvent(self,event):
        if self.pan_drag:
            if event.button()==self.pan_drag[0]:
                self.pan_drag=None
                if self.space_down:self.setCursor(Qt.CursorShape.OpenHandCursor)
                else:self.unsetCursor()
                self.update()
            return
        if event.button()==Qt.MouseButton.LeftButton:
            editing=self.drag is not None
            self.drag=None;self.surface_origin=None;self.host.precision_drag_origin=None
            self.snap_guide=None;self.quad_pointer=None;self.update()
            if editing and self.host.output.isVisible():self.host.output.update()
    def reset_nav_gesture(self):
        self.space_down=False;self.space_pan=False;self.pan_drag=None
        self.unsetCursor()
    def keyPressEvent(self,e):
        if self.clean and e.key()==Qt.Key.Key_B and not e.isAutoRepeat():
            self.host.blackout_btn.click();e.accept();return
        if self.clean and e.key()==Qt.Key.Key_Escape:
            self.hide();return
        if not self.clean:
            ds={Qt.Key.Key_Left:(-1,0),Qt.Key.Key_Right:(1,0),Qt.Key.Key_Up:(0,-1),Qt.Key.Key_Down:(0,1)}
            if e.key() in ds:
                if self.pan_drag or self.space_down:e.accept();return
                a=self.host.p; q=copy.deepcopy(a.quad);i=self.selected; x,y=ds[e.key()]
                factor=10 if e.modifiers()&Qt.KeyboardModifier.ShiftModifier else 1
                if self.host.surface_selection==self.host.edit_mode:
                    if self.host.precision_locked_indices():e.accept();return
                    self.host.remember()
                    self.host.shift_surface(self.host.edit_mode,self.host.surface_base(),x*factor/a.width,y*factor/a.height);return
                if self.host.precision_lock(self.host.selected_geometry()):e.accept();return
                if self.host.edit_mode!='Quad':
                    self.host.remember()
                    self.host.shift_control(x*factor/a.width,y*factor/a.height);return
                q[i][0]+=x*factor/a.width;q[i][1]+=y*factor/a.height
                self.host.apply_quad(q);return
        super().keyPressEvent(e)

class Reporter(QObject):
    progress=Signal(int,int,float)
    done=Signal(object,str)
    nvenc_done=Signal(object,str)

class Main(QMainWindow,ProjectIO,ShowControls,PrecisionControls,AdvancedControls):
    def __init__(self):
        super().__init__();self.setWindowTitle('WARPIFLETTE | Map it. Bake it. Play it.')
        self.resize(1240,780);self.p=Project();self.info=None;self.image=QImage();self.current_project=None
        self.undo=[];self.redo=[];self.busy=None;self.nvenc_testing=False;self.syncing=False;self.grid_key=None;self.grid_image=QImage()
        self.media_epoch=0;self.queued_frame=None;self.pending_frame=None;self.last_video_pts=None
        self.raster_pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='warp-live')
        self.frame_timer=QTimer(self);self.frame_timer.setSingleShot(True)
        self.frame_timer.timeout.connect(self.present_latest)
        self.saves=QTimer(self);self.saves.setSingleShot(True);self.saves.timeout.connect(self.autosave)
        self.player=QMediaPlayer(self);self.audio=QAudioOutput(self);self.audio.setVolume(.6)
        self.player.setAudioOutput(self.audio)
        self.sink=QVideoSink(self);self.player.setVideoSink(self.sink)
        # Never call Python rendering directly from a decoder callback during a seek.
        self.sink.videoFrameChanged.connect(self.frame, Qt.ConnectionType.QueuedConnection)
        self.player.setLoops(QMediaPlayer.Loops.Infinite)
        self.player.errorOccurred.connect(lambda _,s:self.statusBar().showMessage('Aperçu : '+s))
        self.player.positionChanged.connect(self.position)
        self.player.mediaStatusChanged.connect(self.loop_media_status)
        self.range_timer=QTimer(self);self.range_timer.setInterval(12)
        self.range_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.range_timer.timeout.connect(self.enforce_range)
        self.last_range_seek=0.
        self.player.durationChanged.connect(lambda _:self.position(self.player.position()))
        self.player.playbackStateChanged.connect(self.sync_play_glyph)
        self.report=Reporter();self.report.progress.connect(self.progress);self.report.done.connect(self.completed);self.report.nvenc_done.connect(self.nvenc_finished)
        root=QWidget();self.setCentralWidget(root);layout=QVBoxLayout(root)
        nav=WrapCommands();layout.addWidget(nav)
        mark=QLabel('WARPIFLETTE');mark.setObjectName('mark');nav.addWidget(mark);nav.addStretch()
        for title,fn in [('Nouveau',self.new),('Ouvrir',self.open_project),('Enregistrer',self.save),('Remplacer le média',self.import_video),('Démo',self.demo)]:
            nav.addWidget(self.button(title,fn))
        self.project_btn=self.button('Projeter',self.project);self.project_btn.setCheckable(True);nav.addWidget(self.project_btn)
        self.blackout_btn=self.button('Blackout',self.toggle_blackout);self.blackout_btn.setCheckable(True)
        self.blackout_btn.setToolTip('Noir sur la sortie projecteur uniquement (B)');nav.addWidget(self.blackout_btn)
        self.bake=self.button('Exporter MP4',self.start_export);self.bake.setObjectName('bake');nav.addWidget(self.bake)
        body=QHBoxLayout();layout.addLayout(body,1)
        self.preview=Preview(self);self.output=Preview(self,True)
        view=QVBoxLayout();body.addLayout(view,1)
        viewbar=WrapCommands();view.addWidget(viewbar)
        self.view_zoom=QLabel();self.view_zoom.setMinimumWidth(55)
        self.view_zoom.setToolTip('Zoom de l’éditeur : 5 à 1600 %. Molette pour zoomer, clic molette ou Espace + clic gauche pour déplacer.')
        self.preview.zoom_changed.connect(lambda z:self.view_zoom.setText(f'{z:.1f}'.rstrip('0').rstrip('.').replace('.',',')+' %'))
        viewbar.addWidget(self.view_zoom)
        self.view_buttons={}
        for title,mode in [('Ajuster au canevas','canvas'),('Ajuster à tous les objets','objects'),('100 %',None)]:
            bt=self.button(title,lambda mode=mode:self.preview.fit_view(mode))
            self.view_buttons[mode]=bt;viewbar.addWidget(bt)
        self.quad_magnet=icon_button('magnet','Aimant du Quad',self.preview.update,
                                     'Coins et bords à 10 px · Alt pour déplacer librement',checkable=True)
        self.quad_magnet.setChecked(True)
        viewbar.addWidget(self.quad_magnet)
        viewbar.addStretch(1);view.addWidget(self.preview,1)
        box=QGroupBox('Réglages de projection')
        tabs=QTabWidget();tabs.setMinimumWidth(335);tabs.setMaximumWidth(405);body.addWidget(tabs)
        scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setWidget(box);tabs.addTab(scroll,'Projection')
        controls=QFormLayout(box)
        self.media=QLabel('Aucun média');self.media.setWordWrap(True);controls.addRow(self.media)
        self.screens=QComboBox();self.refresh_screens();self.screens.currentIndexChanged.connect(self.screen_selected);controls.addRow('Écran',self.screens)
        controls.addRow(self.button('Reprendre la résolution de l’écran',self.use_screen_pixels))
        self.calibration=QComboBox();self.calibration.addItems(['Média',*PATTERNS])
        self.calibration.currentIndexChanged.connect(self.mire_changed);controls.addRow('Mire',self.calibration)
        self.setup_mire(controls)
        QApplication.instance().screenAdded.connect(lambda _:self.refresh_screens())
        QApplication.instance().screenRemoved.connect(self.projection_screen_removed)
        self.res=QComboBox();self.res.addItem('Personnalisée')
        for w,h in PRESETS:self.res.addItem(f'{w} × {h}',(w,h))
        self.res.activated.connect(self.use_resolution);controls.addRow('Résolution',self.res)
        self.w=QSpinBox();self.h=QSpinBox()
        for s in (self.w,self.h):s.setRange(32,8192);s.setSingleStep(2);s.editingFinished.connect(self.dimensions)
        row=QHBoxLayout();row.addWidget(self.w);row.addWidget(self.h);controls.addRow('Pixels',row)
        self.fit=QComboBox();self.fit.addItems(MODES);self.fit.currentTextChanged.connect(self.placement);controls.addRow('Adaptation',self.fit)
        self.zoom=QDoubleSpinBox();self.zoom.setRange(.01,30);self.zoom.setSingleStep(.05);self.zoom.editingFinished.connect(self.placement);controls.addRow('Échelle',self.zoom)
        self.x=QSpinBox();self.y=QSpinBox()
        for s in (self.x,self.y):s.setRange(-32768,32768);s.editingFinished.connect(self.placement)
        row=QHBoxLayout();row.addWidget(self.x);row.addWidget(self.y);controls.addRow('Décalage X / Y',row)
        self.corner=QComboBox();self.corner.addItems(['1 · haut gauche','2 · haut droite','3 · bas droite','4 · bas gauche'])
        self.corner.currentIndexChanged.connect(self.corner_changed);self.corner.activated.connect(lambda _:setattr(self,'surface_selection',None));controls.addRow('Sommet',self.corner)
        self.coord_x=QDoubleSpinBox();self.coord_y=QDoubleSpinBox()
        for s in (self.coord_x,self.coord_y):s.setDecimals(2);s.setRange(-32768,32768);s.editingFinished.connect(self.corner_coords)
        row=QHBoxLayout();row.addWidget(self.coord_x);row.addWidget(self.coord_y);controls.addRow('X / Y en pixels',row)
        row=QHBoxLayout()
        for title,fn in [('Annuler',lambda:self.history(False)),('Rétablir',lambda:self.history(True)),('Réinitialiser',lambda:self.apply_quad(copy.deepcopy(BASE_QUAD)))]:row.addWidget(self.button(title,fn))
        controls.addRow(row);tip=QLabel('Glisser dans le quad : déplacer la surface.\nFlèches : 1 px, avec Maj : 10 px.');tip.setWordWrap(True);controls.addRow(tip)
        self.audio_pick=QComboBox();self.audio_pick.currentIndexChanged.connect(self.track_selected)
        self.profile=QComboBox();self.profile.addItem('H.264 / Full HD','h264');self.profile.addItem('H.265 / UHD','h265')
        self.profile.currentIndexChanged.connect(self.profile_selected)
        self.fps=QComboBox();self.fps.addItem('Auto : source / cadence nominale','')
        for label,rate in zip(['23,976','24','25','29,97','30','50','59,94','60'],FPS_CHOICES):self.fps.addItem(label,rate)
        self.fps.currentIndexChanged.connect(self.profile_selected)
        self.setup_advanced(tabs)
        self.setup_precision(tabs)
        self.setup_show_controls(tabs)
        self.play=icon_button('play','Lecture',self.toggle,'Espace')
        self.prev_frame=icon_button('prev','Image précédente',lambda:self.step(-1))
        self.next_frame=icon_button('next','Image suivante',lambda:self.step(1))
        playback=group(self.prev_frame,self.play,self.next_frame)
        self.timecode=QLineEdit('00:00:00:00')
        self.timecode.setObjectName('transportTimecode');self.timecode.setFixedSize(116,34)
        self.timecode.setAccessibleName('Timecode actuel')
        self.timecode.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.timecode.returnPressed.connect(self.enter_timecode)
        self.rate_label=QLabel();self.rate_label.setObjectName('transportFps')
        readout=group(self.timecode,self.rate_label)
        self.mute_btn=icon_button('sound','Son actif · Couper le son',self.toggle_mute,'M',True)
        self.audio.mutedChanged.connect(self.sync_audio_glyph)
        self.loop_btn=icon_button('loop','Boucle du média',self.toggle_loop,'L',True)
        self.loop_btn.setChecked(self.player.loops()==QMediaPlayer.Loops.Infinite)
        self.range_loop=icon_button('range','Boucle In/Out',self.toggle_range_loop,'Maj + L',True)
        self.volume=QSlider(Qt.Orientation.Horizontal);self.volume.setFixedWidth(72)
        self.volume.setToolTip('Volume de l’aperçu');self.volume.setAccessibleName('Volume')
        self.volume.setRange(0,100);self.volume.setValue(60)
        self.volume.valueChanged.connect(lambda v:self.audio.setVolume(v/100))
        audio=group(self.mute_btn,self.volume,self.loop_btn,self.range_loop)
        self.in_btn=icon_button('in','Définir le point In',lambda:self.mark_range('in'),'I')
        self.out_btn=icon_button('out','Définir le point Out',lambda:self.mark_range('out'),'O')
        self.all_btn=icon_button('all','Sélectionner tout le média',lambda:self.mark_range('all'))
        self.camera=icon_button('camera','Exporter l’image courante en PNG',self.export_current_png)
        marks=group(self.in_btn,self.out_btn,self.all_btn,self.camera)
        self.timeline=VideoTimeline(self);self.timeline.seek.connect(self.seek_frame)
        self.timeline.selection.connect(self.range_changed)
        self.range_times=QLabel('Total 00:00:00:00  ·  Sélection 00:00:00:00')
        self.range_times.setObjectName('transportDuration')
        self.range_times.setAccessibleName('Durée du média et de la sélection')
        self.transport_strip=TransportStrip(playback,marks,audio,readout,self.timeline,self.range_times)
        layout.addWidget(self.transport_strip)
        self.refresh_range_labels()
        jobs=QHBoxLayout();layout.addLayout(jobs)
        self.bar=QProgressBar();self.bar.hide();jobs.addWidget(self.bar,1)
        self.stop=self.button('Annuler l’export',self.cancel);self.stop.hide();jobs.addWidget(self.stop)
        self.key_refs=[]
        for seq,fn in [('Ctrl+Z',lambda:self.history(False)),('Ctrl+Y',lambda:self.history(True)),('Ctrl+S',self.save),('I',lambda:self.mark_range('in')),('O',lambda:self.mark_range('out')),
                       ('M',self.mute_btn.click),('B',self.blackout_btn.click),('L',self.keyboard_loop),('Shift+L',self.range_loop.click)]:
            k=QShortcut(QKeySequence(seq),self);k.activated.connect(fn);self.key_refs.append(k)
        QApplication.instance().installEventFilter(self)
        self.sync();self.populate_tracks()
        self.calibration.setCurrentText(GRID)
        self.statusBar().showMessage('Grille de démo · Quad. Importe un média pour commencer.')
        self.init_project_io()
    def eventFilter(self,obj,event):
        if not hasattr(self,'preview'):return super().eventFilter(obj,event)
        v=self.preview;typ=event.type()
        strip=getattr(self,'transport_strip',None)
        in_main=isinstance(obj,QWidget) and obj.window() is self
        in_transport=strip is not None and in_main and (obj is strip or strip.isAncestorOf(obj))
        if (in_main and v.drag and v.drag[2]=='corner'
            and typ in (QEvent.Type.KeyPress,QEvent.Type.KeyRelease,QEvent.Type.ShortcutOverride)
            and event.key()==Qt.Key.Key_Alt):
            if v.quad_pointer is not None and typ!=QEvent.Type.ShortcutOverride and not event.isAutoRepeat():
                v.move_quad_vertex(v.quad_pointer,typ==QEvent.Type.KeyPress)
            event.accept();return True
        if in_main and obj is not v and typ in (QEvent.Type.KeyPress,QEvent.Type.KeyRelease,QEvent.Type.ShortcutOverride):
            if event.key() in (Qt.Key.Key_Left,Qt.Key.Key_Right,Qt.Key.Key_Up,Qt.Key.Key_Down):
                if typ==QEvent.Type.KeyPress:v.keyPressEvent(event)
                event.accept();return True
            if (typ==QEvent.Type.KeyPress and event.key() in (Qt.Key.Key_Return,Qt.Key.Key_Enter)
                and in_transport and isinstance(obj,QPushButton) and not event.isAutoRepeat()):
                obj.click();event.accept();return True
        if typ==QEvent.Type.WindowDeactivate and obj is self:
            v.reset_nav_gesture()
        if (typ in (QEvent.Type.ShortcutOverride,QEvent.Type.KeyPress,QEvent.Type.KeyRelease)
            and isinstance(obj,QWidget) and obj.window() is self
            and event.key()==Qt.Key.Key_Space
            and not (event.modifiers()&(Qt.KeyboardModifier.ControlModifier|Qt.KeyboardModifier.AltModifier|Qt.KeyboardModifier.MetaModifier))):
            hovered=v.rect().contains(v.mapFromGlobal(QCursor.pos()))
            input_widget=isinstance(obj,(QLineEdit,QComboBox,QSpinBox,QDoubleSpinBox,QPushButton))
            if v.space_down or obj is v or in_transport or hovered or not input_widget:
                if typ==QEvent.Type.KeyPress and not event.isAutoRepeat():
                    v.space_down=True;v.space_pan=False
                    if not v.drag and obj is v:v.setCursor(Qt.CursorShape.OpenHandCursor)
                elif typ==QEvent.Type.KeyRelease and not event.isAutoRepeat():
                    play=v.space_down and not v.space_pan and not v.pan_drag and not v.drag
                    v.space_down=False;v.space_pan=False
                    if not v.pan_drag:v.unsetCursor()
                    if play:self.toggle()
                event.accept();return True
        return super().eventFilter(obj,event)
    def button(self,title,fn):
        b=QPushButton(title);b.clicked.connect(lambda _:fn());return b
    def tick(self):
        self.geo_revision+=1;self.preview.update_view();self.output.update();self.saves.start(700)
    def sync(self):
        self.syncing=True
        for s,x in [(self.w,self.p.width),(self.h,self.p.height),(self.zoom,self.p.zoom),(self.x,round(self.p.x)),(self.y,round(self.p.y))]:s.setValue(x)
        self.fit.setCurrentText(self.p.mode)
        self.profile.setCurrentIndex(self.profile.findData(self.p.profile))
        self.fps.setCurrentIndex(self.fps.findData(self.p.output_fps))
        index=PRESETS.index((self.p.width,self.p.height))+1 if (self.p.width,self.p.height) in PRESETS else 0
        self.res.setCurrentIndex(index)
        picked=self.screens.findData(self.p.screen)
        if picked>=0:self.screens.setCurrentIndex(picked)
        self.syncing=False;self.corner_changed(self.corner.currentIndex());self.sync_advanced();self.sync_show_controls();self.sync_precision()
    def dimensions(self):
        if (self.p.width,self.p.height)!=(self.w.value(),self.h.value()):
            self.remember();self.p.width,self.p.height=self.w.value(),self.h.value();self.sync();self.tick()
    def use_resolution(self,i):
        if i and self.res.itemData(i)!=(self.p.width,self.p.height):
            self.remember();self.p.width,self.p.height=self.res.itemData(i);self.sync();self.tick()
    def placement(self,*_):
        if self.syncing:return
        val=(self.fit.currentText(),self.zoom.value(),self.x.value(),self.y.value())
        if val!=(self.p.mode,self.p.zoom,self.p.x,self.p.y):
            self.remember();self.p.mode,self.p.zoom,self.p.x,self.p.y=val;self.tick()
    def profile_selected(self,*_):
        if not self.syncing and self.profile.currentData():
            codec=self.profile.currentData(); fps=self.fps.currentData()
            if codec!=self.p.profile or fps!=self.p.output_fps:self.mark_custom()
            self.p.profile=codec;self.p.output_fps=fps
            if self.p.export_pick.profile not in PROFILES[codec]:
                self.p.export_pick=replace(self.p.export_pick,profile=PROFILES[codec][0])
            self.sync_export();self.tick()
    def geometry_state(self):
        return copy.deepcopy({name:getattr(self.p,name) for name in
             ('quad','mesh_n','mesh_on','mesh_points','mesh_offset','masks_on','masks',
               'width','height','mode','zoom','x','y','color','point_locks','flip_x','flip_y')})
    def remember(self):
        snapshot=self.geometry_state()
        if not self.undo or self.undo[-1]!=snapshot:self.undo=(self.undo+[snapshot])[-100:]
        self.redo.clear()
    def apply_quad(self,quad,undo=True):
        if not valid_quad(quad):
            self.statusBar().showMessage('Quad croisé ou trop aplati : ajustement refusé.',2500);return
        if not self.precision_guard(quad,kind="Quad"):return
        if undo:self.remember()
        self.p.quad=quad;self.corner_changed(self.preview.selected);self.tick()
    def history(self,forward):
        src,dest=(self.redo,self.undo) if forward else (self.undo,self.redo)
        current=self.geometry_state()
        while src and src[-1]==current:src.pop()
        if not src:return
        dest.append(current)
        for k,v in src.pop().items():setattr(self.p,k,v)
        self.sync();self.tick()
    def corner_changed(self,i):
        self.preview.selected=i
        x,y=self.p.quad[i]
        self.coord_x.setValue(x*self.p.width);self.coord_y.setValue(y*self.p.height)
        if hasattr(self,'point_pick') and self.edit_mode=='Quad':self.sync_points()
        self.preview.update()
    def corner_coords(self):
        q=copy.deepcopy(self.p.quad);q[self.preview.selected]=[self.coord_x.value()/self.p.width,self.coord_y.value()/self.p.height]
        self.apply_quad(q);self.corner_changed(self.preview.selected)
    def refresh_screens(self):
        pick=self.screens.currentData() or self.p.screen
        self.screens.blockSignals(True);self.screens.clear()
        for i,s in enumerate(QApplication.screens()):
            x=s.geometry(); d=s.devicePixelRatio()
            self.screens.addItem(f'{i+1}. {s.name()} · {round(x.width()*d)} × {round(x.height()*d)}',s.name())
        idx=self.screens.findData(pick)
        if idx>=0:self.screens.setCurrentIndex(idx)
        elif self.screens.count()>1:self.screens.setCurrentIndex(1)
        self.screens.blockSignals(False)
    def projection_screen_removed(self,screen):
        handle=self.output.windowHandle()
        if self.output.isVisible() and (screen is getattr(self,'_projection_screen',None) or (handle and handle.screen()==screen)):
            self.output.hide();self._projection_screen=None
            self.statusBar().showMessage('Écran de projection déconnecté : projection fermée.',6000)
        self.refresh_screens()
        if hasattr(self,'resolved_size'):self.sync_export();self.tick()
    def screen_selected(self):
        self.p.screen=self.screens.currentData() or '';self.sync_export();self.tick()
    def use_screen_pixels(self):
        screens=QApplication.screens();i=self.screens.currentIndex()
        if 0<=i<len(screens):
            geometry=screens[i].geometry();dpr=screens[i].devicePixelRatio()
            w,h=round(geometry.width()*dpr),round(geometry.height()*dpr)
            if min(w,h)<32 or max(w,h)>8192:return self.fail('Résolution hors de la plage de ce moteur.')
            self.p.width,self.p.height=w,h;self.sync();self.tick()
    def demo(self):
        clip=Path(__file__).with_name('demo')/'Mire-son-ProRes.mov'
        if not clip.is_file():return self.fail('Le média de démonstration est absent.')
        try:
            if self.new() is False:return
            self.p.quad=[[.11,.12],[.91,.04],[.84,.93],[.16,.83]]
            self.p.mesh_on=True;self.p.mesh_points[1]=[.5,-.10];self.p.mesh_points[7]=[.5,1.08]
            self.p.masks_on=True;self.p.masks=[dict(points=[[.66,.25],[.80,.29],[.76,.46],[.63,.40]],enabled=True,invert=False,feather=36)]
            self.edit_mode='Mesh';self.sync();self.set_media(clip)
        except Exception as e:self.fail(e)
    def project(self):
        screens=QApplication.screens();i=self.screens.currentIndex()
        if self.output.isVisible(): self.output.hide();return
        if not 0<=i<len(screens):self.project_btn.setChecked(False);return
        self._projection_screen=screens[i]
        # Associate the screen before realization; positioning is advisory on Wayland.
        self.output.setScreen(screens[i])
        if not QApplication.platformName().startswith('wayland'):
            self.output.setGeometry(screens[i].geometry())
        self.output.showFullScreen()
        if len(screens)==1:self.output.activateWindow();self.output.setFocus()
        self.statusBar().showMessage('Échap dans la projection pour la fermer.',5000)
    @Slot(QVideoFrame)
    def frame(self,frame):
        if frame.isValid() and self.info and not self.info.get('still'):
            self.queued_frame=QVideoFrame(frame)
            if not self.frame_timer.isActive():self.frame_timer.start(0)
    def present_latest(self):
        frame,self.queued_frame=self.queued_frame,None
        if frame is None:return
        image=frame.toImage()
        if image.isNull():return
        if self.p.mesh_on or self.p.masks_on or self.p.preview_aa!=1 or self.p.preview_filter!='Bilinéaire':
            image=image.convertToFormat(QImage.Format.Format_RGB888)
        self.image=image
        self.last_video_pts=frame.startTime() if frame.startTime()>=0 else None
        if self.calibration.currentIndex()==0:
            self.preview.update()
            if self.output.isVisible():self.output.update()
    def clear_frames(self):
        self.media_epoch+=1
        self.queued_frame=None;self.last_video_pts=None;self.frame_timer.stop()
        self.image=QImage()
    def source_rate(self):
        return rate_for(self.info or {})
    def pull_source_ms(self,n,center=False):
        info=self.info or {}
        offset=round(1000*(info.get('start',0)-info.get('format_start',0)))
        amount=(Fraction(n)+ (Fraction(1,4) if center else 0))*1000/self.source_rate()
        return max(0,round(amount)+offset)
    def position(self,ms):
        if not hasattr(self,'timeline') or (self.info or {}).get('still'):return
        if not self.timeline.drag and not (self.pending_frame is not None and
            self.player.playbackState()!=QMediaPlayer.PlaybackState.PlayingState):
            n=int(Fraction(max(0,ms-self.pull_source_ms(0)+1),1000)*self.source_rate())
            self.timeline.set_head(n)
        if not self.timecode.hasFocus():
            self.timecode.setText(label(self.timeline.head,self.source_rate()))
    def seek_frame(self,n):
        if not self.timeline.total:return
        self.timeline.set_head(n)
        self.pending_frame=self.timeline.head
        self.timecode.setText(label(self.timeline.head,self.source_rate()))
        self.player.setPosition(min(max(0,self.player.duration()-1),self.pull_source_ms(self.timeline.head,True)))
    def enter_timecode(self):
        if not self.timeline.total:return
        try:
            n=parse(self.timecode.text(),self.source_rate())
            if n>=self.timeline.total:raise ValueError('Ce timecode dépasse la fin du média.')
        except ValueError as e:self.statusBar().showMessage(str(e),4500);self.timecode.selectAll();return
        self.player.pause();self.seek_frame(n);self.timecode.clearFocus();self.preview.setFocus()
    def mark_range(self,kind):
        if (self.info or {}).get('still'):return
        t=self.timeline
        if not t.total:return
        if kind=='in':
            t.set_selection(t.head,max(t.last,t.head+1))
        elif kind=='out':
            t.set_selection(min(t.first,t.head),t.head+1)
        else:
            t.set_selection(0,t.total)
            self.p.in_frame=0;self.p.out_frame=None
    def range_changed(self,a,b):
        self.p.in_frame=a;self.p.out_frame=None if b==self.timeline.total else b
        if b-a==1:self.export_scope.setCurrentIndex(self.export_scope.findData('range'))
        self.refresh_range_labels();self.sync_export_format();self.saves.start(700)
    def refresh_range_labels(self):
        t=self.timeline;r=self.source_rate()
        info=self.info or {}
        fps=info.get('fps')
        varying=bool(fps and info.get('nominal') and abs(fps-info['nominal'])>Fraction(1,20))
        display=(f'{float(fps):.3f}'.rstrip('0').rstrip('.').replace('.',',')+' i/s') if fps else '— i/s'
        self.rate_label.setText(display+(' · VFR' if varying else ''))
        self.rate_label.setToolTip(('Cadence source : '+str(fps)+' images/s') if fps else 'Cadence du média')
        self.range_times.setText('Total  '+label(t.total,r)+'\nIn/Out '+label(t.last-t.first,r))
        info=self.info or {}
        vfr=bool(info.get('fps') and info.get('nominal') and abs(info['fps']-info['nominal'])>Fraction(1,20))
        self.timecode.setToolTip('Tape HH:MM:SS:FF puis Entrée. '+
            ('Source détectée à cadence variable : repère sur la cadence nominale.' if vfr else 'Timecode non-drop, cadence source.'))
    def reset_transport(self):
        self.pending_frame=None
        self.timeline.reset(count_for(self.info) if self.info else 0,self.p.in_frame,self.p.out_frame)
        if self.timeline.total and self.timeline.last-self.timeline.first==1:
            self.export_scope.setCurrentIndex(self.export_scope.findData('range'))
        self.sync_export_format()
        self.timecode.setText(label(0,self.source_rate()))
        self.refresh_range_labels()
        self.last_range_seek=0.
    def toggle(self):
        if (self.info or {}).get("still"):return
        if self.player.playbackState()==QMediaPlayer.PlaybackState.PlayingState:self.player.pause()
        else:
            self.pending_frame=None;self.player.play();self.enforce_range()
    def step(self,sign):
        if self.timeline.total:
            self.player.pause()
            self.seek_frame(self.timeline.head+sign)
    def sync_play_glyph(self,state):
        if not hasattr(self,'play'):return
        playing=state==QMediaPlayer.PlaybackState.PlayingState
        set_glyph(self.play,'pause' if playing else 'play','Pause' if playing else 'Lecture','Espace')
    def sync_audio_glyph(self,muted):
        self.mute_btn.setChecked(muted)
        set_glyph(self.mute_btn,'mute' if muted else 'sound',
                  'Muet · Rétablir le son' if muted else 'Son actif · Couper le son','M')
    def keyboard_loop(self):
        if (self.info or {}).get("still"):return
        if self.range_loop.isChecked():self.range_loop.click()
        else:self.loop_btn.click()
    def toggle_mute(self):self.audio.setMuted(self.mute_btn.isChecked())
    def toggle_loop(self):
        if self.loop_btn.isChecked():
            self.range_loop.setChecked(False);self.range_timer.stop()
        self.player.setLoops(QMediaPlayer.Loops.Infinite if self.loop_btn.isChecked() else QMediaPlayer.Loops.Once)
    def toggle_range_loop(self):
        if self.range_loop.isChecked():
            self.loop_btn.setChecked(False);self.player.setLoops(QMediaPlayer.Loops.Once)
            self.last_range_seek=0.;self.range_timer.start();self.enforce_range()
        else:self.range_timer.stop()
    def enforce_range(self):
        if not self.timeline.total or not self.range_loop.isChecked() or self.timeline.drag or self.player.playbackState()!=QMediaPlayer.PlaybackState.PlayingState:return
        ms=self.player.position();a=self.pull_source_ms(self.timeline.first);b=self.pull_source_ms(self.timeline.last)
        now=time.monotonic()
        if (ms<a-2 or ms>=b) and (now-self.last_range_seek>min(.065,.75/float(self.source_rate()))):
            self.last_range_seek=now;self.seek_frame(self.timeline.first)
    def loop_media_status(self,status):
        if (status==QMediaPlayer.MediaStatus.EndOfMedia and hasattr(self,'range_loop')
            and self.range_loop.isChecked() and self.timeline.total):
            self.seek_frame(self.timeline.first);self.player.play()
    def mire_changed(self,index):
        identify=self.calibration.currentText()==IDENTIFICATION
        self.mire_name.setVisible(identify);self.mire_name_label.setVisible(identify)
        if identify:
            self.refresh_mire_clock()
            self.mire_timer.start()
        else:self.mire_timer.stop()
        self.sync_export_format()
        self.mire_visual_changed()

    def refresh_mire_clock(self):
        value=time.strftime('%d/%m/%Y · %H:%M:%S')
        if value!=self.mire_clock:
            self.mire_clock=value;self.mire_visual_changed()

    def pattern_preview(self):
        p=self.p;kind=self.calibration.currentText()
        factor=min(1.,1280/max(p.width,p.height))
        dims=max(2,round(p.width*factor)),max(2,round(p.height*factor))
        title=clock='';resolution=None
        if kind==IDENTIFICATION:
            title=self.mire_name.text()
            clock=self.mire_clock
            try:resolution=output_size(p.export_pick,(p.width,p.height),self.projector_pixels())
            except ValueError:resolution=(p.width,p.height)
        key=(*dims,kind,title,resolution,clock,p.width,p.height)
        if self.grid_key!=key:
            self.grid_image=pattern_image(*dims,kind,title=title,output_size=resolution,clock=clock,canvas_size=(p.width,p.height))
            self.grid_key=key
        return self.grid_image

    def populate_tracks(self):
        self.audio_pick.blockSignals(True);self.audio_pick.clear()
        self.audio_pick.addItem('Sans son',-1)
        for i,a in enumerate((self.info or {}).get('audio',[])):
            self.audio_pick.addItem(f"{i+1}. {a['codec_name']} · {a.get('channels','?')} canaux",i)
        self.audio_pick.setCurrentIndex(max(0,self.audio_pick.findData(self.p.audio)))
        self.audio_pick.blockSignals(False)
    def track_selected(self):
        if self.audio_pick.currentData() is None:return
        if self.p.audio!=self.audio_pick.currentData():self.mark_custom();self.sync_export()
        self.p.audio=self.audio_pick.currentData()
        self.player.setActiveAudioTrack(self.p.audio)
        self.tick()
    def fail(self,e): QMessageBox.warning(self,'WARPIFLETTE',str(e))
    def accel_snapshot(self):
        p=copy.deepcopy(self.p)
        p.projector_size=list(self.projector_pixels() or [])
        if not p.output_fps and self.info:
            p._nvenc_fps=str(self.info['cadence'])
        return p
    def still_format(self):
        t=getattr(self,'timeline',None)
        return bool(self.calibration.currentIndex()>0 or (self.info or {}).get('still') or (t and t.total and t.last-t.first==1 and self.export_scope.currentData()=='range'))
    def sync_export_format(self):
        if not hasattr(self,'accel'):return
        png=self.still_format()
        self.export_format_text.setText('PNG — image fixe' if png else 'MP4 — vidéo')
        self.bake.setText('Exporter PNG' if png else 'Exporter MP4')
        video_widgets=(self.profile,self.profile_hint,self.fps,self.audio_pick,self.audio_codec_pick,
                       self.audio_hz,self.audio_channels,self.bitrate_mode,self.bitrate,self.crf,
                       self.audio_rate,self.allow_copy,self.allow_acopy,self.level,self.board_pick)
        for w in video_widgets:w.setEnabled(not png)
        for w in self.safe_buttons.values():w.setEnabled(not png)
        if hasattr(self,'camera'):self.camera.setEnabled(bool((self.info or self.calibration.currentIndex()>0) and not self.busy and not self.nvenc_testing))
        self.sync_acceleration()
    def sync_acceleration(self):
        p=self.accel_snapshot(); route=hardware_ready(p); ready=route is not None; eligible=nvenc_key(p) is not None
        held=self.accel.blockSignals(True)
        self.accel.setChecked(ready and (self.p.encoder=='Hardware' or (self.p.encoder=='NVENC' and route.kind=='nvenc')))
        self.accel.blockSignals(held)
        png=self.still_format()
        self.accel.setEnabled(not png and ready and not self.busy and not self.nvenc_testing)
        self.accel_test.setEnabled(not png and eligible and not ready and not self.busy and not self.nvenc_testing)
        self.accel_label.setText('PNG : pas d’encodage vidéo ou audio.' if png else
            'Test en cours…' if self.nvenc_testing else
            f'MP4 de test vérifié : {route.label}. Coche pour utiliser cet encodeur.' if ready else
            'CPU par défaut. Test matériel requis pour ce réglage.' if eligible else
            'Cet export reste sur le CPU (CBR/BrightSign ou dimensions non prises en charge).')
    def start_nvenc_test(self):
        if self.busy or self.nvenc_testing or self.still_format():return
        p=self.accel_snapshot()
        if nvenc_key(p) is None:return
        answer=QMessageBox.question(self,'Tester l’encodage matériel',
            'Sauvegarde ton travail avant de lancer ce test. Un pilote instable peut figer le système. Lancer un court encodage de test ?',
            QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)
        if answer!=QMessageBox.StandardButton.Yes:return
        self.nvenc_testing=True;self.bake.setEnabled(False);self.sync_export_format()
        def run():
            ok,msg=validate_hardware(p);self.report.nvenc_done.emit(ok,msg)
        threading.Thread(target=run,daemon=False).start()
    def nvenc_finished(self,ok,msg):
        self.nvenc_testing=False;self.bake.setEnabled(True);self.sync_export_format()
        self.statusBar().showMessage(msg,15000)
    def start_export(self):
        if self.busy or self.nvenc_testing:return
        if self.calibration.currentIndex()>0:self.choose_pattern_png();return
        if not self.info:return
        if self.still_format():
            self.choose_png(0 if self.info.get("still") else self.timeline.first);return
        source=Path(self.p.media)
        scope=self.export_scope.currentData()
        interval=export_span(scope,self.timeline.head,self.timeline.first,self.timeline.last,self.info)
        suffix={'all':'-map','range':'-in-out','quick':'-test-10s'}[scope]
        out,_=QFileDialog.getSaveFileName(self,'Exporter',str(source.with_name(source.stem+suffix+'.mp4')),'MP4 (*.mp4)',options=QFileDialog.Option.DontConfirmOverwrite)
        if not out:return
        if not out.lower().endswith('.mp4'):out+='.mp4'
        snapshot=self.accel_snapshot()
        route=hardware_ready(snapshot) if self.accel.isChecked() else None
        snapshot.encoder='Hardware' if route else 'CPU'
        if route:snapshot._encoder_label=route.label
        self.prepare_output(out,snapshot,lambda dst,cancel:export(snapshot,dst,self.report.progress.emit,cancel,interval=interval),interval=interval)
    def export_current_png(self):
        if self.busy or self.nvenc_testing:return
        if self.calibration.currentIndex()>0:self.choose_pattern_png();return
        if not self.info:return
        # For a variable-rate source, use the displayed frame timestamp if it is available.
        info=self.info
        varying=bool(info['nominal'] and abs(info['fps']-info['nominal'])>Fraction(1,20))
        pts=self.last_video_pts if varying and self.calibration.currentIndex()==0 else None
        offset=Fraction(str(info['start']-info['format_start']))
        at=max(Fraction(0),Fraction(pts,1000000)-offset-Fraction(1,1000000)) if pts is not None else None
        self.choose_png(self.timeline.head,at)
    def choose_pattern_png(self):
        kind=self.calibration.currentText()
        title=self.mire_name.text() if kind==IDENTIFICATION else ''
        import re
        stem=re.sub(r'[^\w-]+','-',title.strip() or kind,flags=re.UNICODE).strip('-')[:60] or 'Mire'
        snapshot=self.accel_snapshot()
        try:w,h=output_size(snapshot.export_pick,(snapshot.width,snapshot.height),tuple(snapshot.projector_size) or None)
        except ValueError as exc:self.fail(exc);return
        out,_=QFileDialog.getSaveFileName(self,'Exporter la mire',f'{stem}-{w}x{h}.png','PNG (*.png)',
                           options=QFileDialog.Option.DontConfirmOverwrite)
        if not out:return
        if not out.lower().endswith('.png'):out+='.png'
        def job(dst,cancel):
            stamp=time.strftime('%d/%m/%Y · %H:%M:%S') if kind==IDENTIFICATION else ''
            return export_pattern_png(snapshot,dst,kind,title,stamp,self.report.progress.emit,cancel)
        self.prepare_output(out,snapshot,job,png=True)

    def choose_png(self,frame,at=None):
        source=Path(self.p.media)
        when=Fraction(frame)/self.source_rate() if at is None else at
        suffix=label(frame,self.source_rate()).replace(':','-')
        out,_=QFileDialog.getSaveFileName(self,'Exporter une image fixe',
                  str(source.with_name(source.stem+'-'+suffix+'.png')),'PNG (*.png)',options=QFileDialog.Option.DontConfirmOverwrite)
        if not out:return
        if not out.lower().endswith('.png'):out+='.png'
        snapshot=self.accel_snapshot()
        self.prepare_output(out,snapshot,lambda dst,cancel:export_png(snapshot,dst,when,self.report.progress.emit,cancel),png=True)
    def prepare_output(self,out,snapshot,job,png=False,interval=None):
        target=Path(out)
        existing=None
        try:
            if snapshot.media and (target.resolve()==Path(snapshot.media).resolve() or (target.exists() and Path(snapshot.media).exists() and target.samefile(snapshot.media))):
                raise ValueError('Le média original ne peut pas être remplacé.')
            if target.is_symlink() or (target.exists() and not target.is_file()):
                raise ValueError('Choisis un fichier de destination ordinaire.')
            if target.exists():
                existing=self.output_identity(target)
                if QMessageBox.question(self,'Remplacer le fichier existant ?',str(target))!=QMessageBox.StandardButton.Yes:return
            plan=export_plan(snapshot,out,self.info,interval=interval,png=png)
            if not confirm_export_plan(self,plan):return
        except (ValueError,OSError) as exc:self.fail(exc);return
        def execute(cancel):
            if existing is None:return job(out,cancel)
            with tempfile.TemporaryDirectory(prefix='.warpiflette-',dir=target.parent) as temp:
                staged=Path(temp)/target.name
                result=job(str(staged),cancel)
                if cancel.is_set():raise ValueError('Export annulé.')
                if target.is_symlink() or self.output_identity(target)!=existing:
                    raise ValueError('Le fichier de destination a changé. Il n’a pas été écrasé.')
                os.replace(staged,target)
                return result
        self.run_export(out,execute,plan=plan)
    @staticmethod
    def output_identity(path):
        st=path.stat()
        return (st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns)
    def run_export(self,out,job,plan=None):
        cancel=self.busy=threading.Event()
        self.bake.setEnabled(False);self.sync_export_format()
        self.bar.show();self.stop.show();self.bar.setValue(0)
        self.statusBar().showMessage('Rendu hors ligne : '+out)
        def run():
            try:
                result=job(cancel)
                if plan is not None:result["quality"]=inspect_export(out,plan,result)
                self.report.done.emit(result,out)
            except Exception as e:self.report.done.emit(None,str(e))
        threading.Thread(target=run,daemon=False).start()
    def cancel(self):
        if self.busy:self.busy.set();self.statusBar().showMessage('Annulation du rendu…')
    def progress(self,n,total,sec):
        rate=n/max(.01,sec); eta=max(0,total-n)/rate
        self.bar.setValue(min(99,round(n*100/max(1,total))))
        self.bar.setFormat(f'%p% · {n} images · {rate:.1f} i/s · environ {eta:.0f} s restantes')
    def completed(self,result,msg):
        self.busy=None;self.bake.setEnabled(True);self.stop.hide();self.bar.hide();self.sync_export_format()
        if result and result.get('format')=='PNG':
            self.statusBar().showMessage(f"PNG vérifié : {result['width']} × {result['height']} — {msg}")
            if result.get("quality"):show_export_report(self,msg,result["quality"])
            return
        filepath=msg
        if result and result.get("gpu_fallback"):msg="Encodage matériel interrompu, export refait sur CPU : "+msg
        if result:self.statusBar().showMessage(f"Export vérifié : {result['frames']} images · {result['route']} · {result['video_mbps']:.1f} Mb/s · {msg}")
        if result and result.get('quality'):show_export_report(self,filepath,result['quality'])
        elif not result and msg=='Export annulé.':self.statusBar().showMessage(msg)
        elif not result:self.fail(msg)
    def closeEvent(self,event):
        if self.nvenc_testing:event.ignore();return
        if self.busy:
            self.cancel();event.ignore();return
        if not self.confirm_leave():event.ignore();return
        self.frame_timer.stop()
        self.raster_pool.shutdown(wait=False,cancel_futures=True)
        self.mire_timer.stop()
        self.output.close();self.finish_project_io();super().closeEvent(event)

STYLE='''QWidget{background:#13141b;color:#f2eee9;font-family:"Segoe UI";font-size:13px}
QGroupBox{border:1px solid #3a3844;border-radius:8px;margin-top:12px;padding:12px 8px 8px}
QGroupBox::title{left:10px;subcontrol-origin:margin;padding:0 6px}
QPushButton,QComboBox,QSpinBox,QDoubleSpinBox{background:#242531;border:1px solid #444654;border-radius:6px;padding:6px}
QPushButton:hover{border-color:#f5a46f} QPushButton:checked{border:2px solid #ffa461;background:#513225;color:#fff4ea} QPushButton:disabled{color:#787781}
QLabel#mark{color:#ffb07a;font-size:23px;font-weight:800;letter-spacing:1px}
QPushButton#bake{background:#f59b5e;color:#171218;font-weight:700;padding:8px 13px}
QSlider::groove:horizontal{height:4px;background:#4b4857}QSlider::handle:horizontal{background:#f59b5e;width:12px;margin:-4px 0;border-radius:5px}
QProgressBar{border:1px solid #444654;text-align:center;padding:2px;} QProgressBar::chunk{background:#b75723;}'''

def main():
    app=QApplication(sys.argv);app.setApplicationName('WARPIFLETTE');app.setStyle('Fusion');app.setStyleSheet(STYLE)
    window=Main();window.show()
    if '--smoke' in sys.argv:QTimer.singleShot(300,window.close)
    elif len(sys.argv)>1 and Path(sys.argv[1]).is_file():
        try:window.set_media(sys.argv[1])
        except Exception as e:window.fail(e)
    else:QTimer.singleShot(0,window.offer_recovery)
    return app.exec()

if __name__=='__main__':sys.exit(main())

