
"""V0.2 panels; kept separate from transport, save and projection."""
import copy
from dataclasses import replace
from warp_export_settings import (SIZES,CUSTOM,SAFE_HD,SAFE_UHD,PROFILES,AUDIO_SAMPLING,preset,change)
from PySide6.QtCore import QPointF
from PySide6.QtGui import QTransform,QPolygonF
from PySide6.QtWidgets import QFormLayout,QHBoxLayout,QComboBox,QSpinBox,QDoubleSpinBox,QLabel,QLineEdit,QWidget,QScrollArea,QCheckBox
from warp_geometry import DENSITIES, FILTERS, identity, validate_mesh, valid_polygon

class AdvancedControls:
    def setup_advanced(self,tabs):
        self.edit_mode='Quad';self.geo_revision=0;self.surface_selection=None;self.point_selection={'Mesh':0,'Masques':0};self.mask_index=0
        def page(title):
            w=QWidget();scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setWidget(w);tabs.addTab(scroll,title);return QFormLayout(w)
        def combo(form,name,items,fn):
            w=QComboBox()
            for item in items:
                text,value=item if isinstance(item,tuple) else (str(item),item)
                w.addItem(text,value)
            w.currentIndexChanged.connect(fn);form.addRow(name,w);return w
        def toggle(form,name,fn):
            w=self.button(name,fn);w.setCheckable(True);form.addRow(w);return w
        def spin(form,name,minimum,maximum,step,fn,decimal=False):
            w=QDoubleSpinBox() if decimal else QSpinBox()
            w.setRange(minimum,maximum);w.setSingleStep(step);w.valueChanged.connect(fn);form.addRow(name,w);return w
        f=page('Déformations')
        self.tool_pick=combo(f,'Outil',['Quad','Mesh','Masques'],self.tool_changed)
        self.mesh_btn=toggle(f,'Mesh Warp',self.mesh_toggle)
        self.mesh_size=combo(f,'Grille',[(f'{n} × {n}',n) for n in DENSITIES],self.change_density)
        f.addRow(self.button('Réinitialiser le maillage',self.reset_mesh))
        self.mask_btn=toggle(f,'Masques',self.masks_toggle)
        self.mask_pick=combo(f,'Masque',[],self.mask_chosen)
        row=QHBoxLayout()
        for name,fn in [('Ajouter',self.add_mask),('Supprimer',self.remove_mask)]:row.addWidget(self.button(name,fn))
        f.addRow(row)
        self.mask_enabled=toggle(f,'Masque sélectionné actif',self.update_mask)
        self.mask_invert=toggle(f,'Inverser le masque',self.update_mask)
        self.feather=spin(f,'Contour doux (px)',0,1000,1,self.update_mask,True)
        row=QHBoxLayout()
        for name,fn in [('Ajouter sommet',self.add_vertex),('Retirer sommet',self.remove_vertex)]:row.addWidget(self.button(name,fn))
        f.addRow(row)
        self.point_pick=combo(f,'Point actif',[],self.point_chosen)
        tip=QLabel('Flèches : 1 px · Maj + flèches : 10 px.\nGlisser le masque : déplacer. Carré : échelle. Cercle : rotation.');tip.setWordWrap(True);f.addRow(tip)
        f=page('Qualité')
        engines=QLabel('Décodage de l’aperçu : Qt, selon le système.\nRendu du mapping : CPU.\nEncodage à l’export : CPU ou matériel, après un essai d’encodage.')
        engines.setWordWrap(True);f.addRow(engines)
        self.pre_size=combo(f,'Aperçu (grand axe)',[(f'{n} px',n) for n in (480,960,1920)],self.quality_changed)
        aa=[('Désactivé',1),('2 échantillons',2),('4 échantillons',4),('8 échantillons',8)]
        self.pre_aa=combo(f,'Anticrénelage aperçu',aa,self.quality_changed)
        self.exp_aa=combo(f,'Anticrénelage export',aa,self.quality_changed)
        self.pre_filter=combo(f,'Filtre aperçu',list(FILTERS),self.quality_changed)
        self.exp_filter=combo(f,'Filtre export',list(FILTERS),self.quality_changed)
        self.ss=combo(f,'Supersampling export',[('×1 · Standard',1.),('×1,5',1.5),('×2',2.)],self.quality_changed)
        note=QLabel('Anticrénelage des bords calculé en logiciel. Le supersampling traite aussi l’intérieur de l’image, mais augmente le temps et la mémoire du rendu.');note.setWordWrap(True);f.addRow(note)
        f=page('Export')
        self.export_scope=combo(f,'À exporter',[
            ('Média entier','all'),('Plage In/Out','range'),('Test rapide de 10 secondes','quick')],lambda *_:self.sync_export_format())
        self.export_format_text=QLabel('MP4 — vidéo');f.addRow('Format',self.export_format_text)
        self.export_scope.setToolTip('Le test démarre à la tête de lecture et garde tous les réglages d’export.')
        self.safe_buttons={}
        for name in (SAFE_HD,SAFE_UHD,CUSTOM):
            btn=self.button(name,lambda name=name:self.apply_profile(name))
            btn.setCheckable(True);self.safe_buttons[name]=btn;f.addRow(btn)
        modes=[(f'{n} · {w} × {h}',n) for n,(w,h) in SIZES.items()]
        modes.extend([('Résolution du canevas','canvas'),('Résolution du projecteur','projector'),('Résolution personnalisée','custom')])
        self.export_size_pick=combo(f,'Résolution',modes,self.video_audio_changed)
        self.export_w=QSpinBox();self.export_h=QSpinBox()
        for w in (self.export_w,self.export_h):
            w.setRange(32,8192);w.setSingleStep(2);w.valueChanged.connect(self.video_audio_changed)
        self.export_dims=QWidget(); row=QHBoxLayout(self.export_dims);row.setContentsMargins(0,0,0,0)
        row.addWidget(self.export_w);row.addWidget(QLabel('×'));row.addWidget(self.export_h)
        f.addRow('Largeur × hauteur',self.export_dims)
        self.resolved_size=QLabel();f.addRow('Sortie effective',self.resolved_size)
        self.profile_hint=combo(f,'Profil vidéo',[],self.video_audio_changed)
        f.insertRow(f.rowCount()-1,'Codec vidéo',self.profile)
        f.addRow('Cadence',self.fps)
        self.export_aa_row=combo(f,'Anticrénelage',aa,self.quality_changed)
        self.export_filter_row=combo(f,'Filtre de texture',list(FILTERS),self.quality_changed)
        self.export_ss_row=combo(f,'Supersampling',[('×1 · Standard',1.),('×1,5',1.5),('×2',2.)],self.quality_changed)
        f.addRow('Piste source',self.audio_pick)
        self.audio_codec_pick=combo(f,'Codec audio',['AAC-LC','Sans son'],self.video_audio_changed)
        self.audio_hz=combo(f,'Échantillonnage',[(f'{n/1000:g} kHz',n) for n in AUDIO_SAMPLING],self.video_audio_changed)
        self.audio_channels=combo(f,'Canaux',[('Mono',1),('Stéréo',2)],self.video_audio_changed)
        self.bitrate_mode=combo(f,'Contrôle débit',['CRF','VBR plafonné','CBR'],self.settings_changed)
        self.bitrate=spin(f,'Vidéo (Mb/s)',1,150,.5,self.settings_changed,True)
        self.crf=spin(f,'CRF / CQ',0,51,1,self.settings_changed)
        self.audio_rate=combo(f,'AAC (kb/s)',[128,160,192,224,256,288],self.settings_changed)
        self.allow_copy=toggle(f,'Copier le flux vidéo si conforme',self.settings_changed)
        self.allow_acopy=toggle(f,'Copier l’AAC si conforme',self.settings_changed)
        self.accel=QCheckBox('Accélération matérielle à l’export')
        self.accel.toggled.connect(self.settings_changed);f.addRow(self.accel)
        self.accel_label=QLabel();self.accel_label.setWordWrap(True);f.addRow(self.accel_label)
        self.accel_test=self.button('Tester l’encodage matériel…',self.start_nvenc_test);f.addRow(self.accel_test)
        self.level=combo(f,'Niveau',[('Auto',''),'4.1','4.2','5.0','5.1','5.2','6.0'],self.settings_changed)
        self.board_pick=combo(f,'BrightSign',['Non renseigné','LS425','LS445','HD225 / HD1025'],self.settings_changed)
        note=QLabel('Profils génériques à 20 Mb/s. Vérifie le modèle BrightSign : la lecture UHD n’est pas disponible sur tous les boîtiers.');note.setWordWrap(True);f.addRow(note)

    def sync_advanced(self):
        old=self.syncing;self.syncing=True
        try:
            p=self.p
            for w,x in [(self.tool_pick,self.edit_mode),(self.mesh_size,p.mesh_n),(self.pre_size,p.preview_res),
                (self.pre_aa,p.preview_aa),(self.exp_aa,p.export_aa),(self.pre_filter,p.preview_filter),(self.exp_filter,p.export_filter),(self.ss,p.supersample),
                (self.bitrate_mode,p.bitrate_mode),(self.audio_rate,p.audio_bitrate),(self.level,p.level),(self.board_pick,p.board)]:
                w.setCurrentIndex(w.findData(x))
            for w,x in [(self.bitrate,p.bitrate),(self.crf,p.crf)]:w.setValue(x)
            for w,x in [(self.mesh_btn,p.mesh_on),(self.mask_btn,p.masks_on),(self.allow_copy,p.direct_copy),(self.allow_acopy,p.audio_copy)]:
                w.setChecked(x)
            self.mask_pick.clear()
            for i,m in enumerate(p.masks):self.mask_pick.addItem(f'Masque {i+1}',i)
            self.mask_index=min(self.mask_index,max(0,len(p.masks)-1));self.mask_pick.setCurrentIndex(self.mask_index if p.masks else -1)
            m=self.mask_obj()
            for w in [self.mask_enabled,self.mask_invert,self.feather]:w.setEnabled(m is not None)
            self.mask_enabled.setChecked(bool(m and m['enabled']));self.mask_invert.setChecked(bool(m and m['invert']));self.feather.setValue(m['feather'] if m else 0)
            self.sync_points();self.sync_export()
        finally:self.syncing=old

    def sync_points(self):
        old=self.point_pick.blockSignals(True)
        try:
            points=self.control_points()
            self.point_pick.clear()
            for i in range(len(points)):self.point_pick.addItem(str(i+1),i)
            self.point_pick.setCurrentIndex(self.selected_geometry())
        finally:self.point_pick.blockSignals(old)
        self.sync_precision()

    def tool_changed(self,*_):
        if self.syncing:return
        self.edit_mode=self.tool_pick.currentData() or 'Quad';self.surface_selection=None
        self.sync_points();self.preview.setFocus();self.preview.update()
    def point_chosen(self,*_):
        if not self.syncing:self.select_geometry(self.point_pick.currentIndex());self.preview.setFocus();self.preview.update()
    def selected_geometry(self):
        if self.edit_mode=='Quad':return self.preview.selected
        return min(self.point_selection[self.edit_mode],max(0,len(self.control_points())-1))
    def select_geometry(self,i):
        if i<0:return
        self.surface_selection=None
        if self.edit_mode=='Quad':self.corner.setCurrentIndex(i);self.preview.selected=i
        else:self.point_selection[self.edit_mode]=i
        self.sync_points()
    def mask_obj(self):return self.p.masks[self.mask_index] if 0<=self.mask_index<len(self.p.masks) else None
    def mask_chosen(self,*_):
        if not self.syncing and self.mask_pick.currentIndex()>=0:
            self.mask_index=self.mask_pick.currentIndex();self.surface_selection='Masques';self.sync_advanced();self.preview.update()
    def mesh_toggle(self):
        self.remember();self.p.mesh_on=self.mesh_btn.isChecked();self.edit_mode='Mesh' if self.p.mesh_on else 'Quad'
        self.sync_advanced();self.tick()
    def change_density(self,*_):
        if self.syncing or self.mesh_size.currentData() is None:return
        n=self.mesh_size.currentData()
        if n!=self.p.mesh_n:
            # A new grid is independent from the quad, and density changes are explicit resets.
            self.remember();self.precision_reindex('reset_mesh');self.p.mesh_n=n;self.p.mesh_points=identity(n);self.point_selection['Mesh']=0;self.sync_advanced();self.tick()
    def reset_mesh(self):
        self.remember();self.precision_reindex('reset_mesh');self.p.mesh_points=identity(self.p.mesh_n);self.p.mesh_offset=[0.,0.];self.sync_advanced();self.tick()
    def masks_toggle(self):
        self.remember();self.p.masks_on=self.mask_btn.isChecked();self.edit_mode='Masques' if self.p.masks_on else 'Quad'
        self.sync_advanced();self.tick()
    def add_mask(self):
        if len(self.p.masks)>=12:return self.statusBar().showMessage('Maximum 12 masques.',3000)
        self.remember();self.p.masks.append(dict(points=[[.20,.20],[.40,.20],[.40,.40],[.20,.40]],enabled=True,invert=False,feather=0))
        self.mask_index=len(self.p.masks)-1;self.p.masks_on=True;self.edit_mode='Masques';self.point_selection['Masques']=0
        self.sync_advanced();self.preview.setFocus();self.tick()
    def remove_mask(self):
        if self.mask_obj() is not None:
            self.remember();self.precision_reindex('delete_mask',self.mask_index);self.p.masks.pop(self.mask_index);self.sync_advanced();self.tick()
    def update_mask(self,*_):
        if self.syncing:return
        m=self.mask_obj()
        if m is not None:
            self.remember();m.update(enabled=self.mask_enabled.isChecked(),invert=self.mask_invert.isChecked(),feather=self.feather.value());self.tick()
    def add_vertex(self):
        m=self.mask_obj()
        if not m or len(m['points'])>=64:return
        points=copy.deepcopy(m['points']);i=min(self.point_selection['Masques'],len(points)-1)
        a,b=points[i],points[(i+1)%len(points)];points.insert(i+1,[(a[0]+b[0])/2,(a[1]+b[1])/2])
        if valid_polygon(points):
            self.remember();self.precision_reindex('insert_vertex',i+1);m['points']=points;self.point_selection['Masques']=i+1;self.sync_points();self.preview.setFocus();self.tick()
    def remove_vertex(self):
        m=self.mask_obj()
        if not m or len(m['points'])<=3:return
        points=copy.deepcopy(m['points']);i=min(self.point_selection['Masques'],len(points)-1)
        if i in self.p.point_locks.get(f'Mask:{self.mask_index}',[]):return
        points.pop(i)
        if valid_polygon(points):
            self.remember();self.precision_reindex('delete_vertex',i);m['points']=points;self.sync_points();self.preview.setFocus();self.tick()
    def control_points(self):
        if self.edit_mode=='Mesh':return self.p.mesh_points
        if self.edit_mode=='Masques':return (self.mask_obj() or {}).get('points',[])
        return self.p.quad
    def homography(self,invert=False):
        a=QPolygonF([QPointF(*p) for p in [[0,0],[1,0],[1,1],[0,1]]])
        b=QPolygonF([QPointF(*p) for p in self.p.quad]);t=QTransform()
        QTransform.quadToQuad(a,b,t)
        return t.inverted()[0] if invert else t
    def display_points(self):
        t=self.homography() if self.edit_mode=='Mesh' else QTransform()
        offset=QPointF(*self.p.mesh_offset) if self.edit_mode=='Mesh' else QPointF()
        return [t.map(QPointF(*p))+offset for p in self.control_points()]
    def apply_control(self,points):
        if not self.precision_guard(points):return
        try:
            if self.edit_mode=='Mesh':
                validate_mesh(self.p.mesh_n,points);self.p.mesh_points=points
            elif self.edit_mode=='Masques' and self.mask_obj():
                if not valid_polygon(points):raise ValueError('Polygone croisé ou trop petit.')
                self.mask_obj()['points']=points
            else:return
        except ValueError as e:self.statusBar().showMessage(str(e),2500);return
        self.tick()
    def shift_control(self,projected_dx,projected_dy):
        points=copy.deepcopy(self.control_points())
        if not points:return
        i=self.selected_geometry();pt=self.display_points()[i]+QPointF(projected_dx,projected_dy)
        if self.edit_mode=='Mesh':pt=self.homography(True).map(pt-QPointF(*self.p.mesh_offset))
        points[i]=[pt.x(),pt.y()];self.apply_control(points)
    def shift_surface(self,kind,base,dx,dy):
        if kind=='Mesh':
            if self.precision_locked_indices():return self.statusBar().showMessage('Un point du maillage est verrouillé.',2500)
            offset=[base[0]+dx,base[1]+dy]
            if max(map(abs,offset))<=4:self.p.mesh_offset=offset;self.tick()
        elif kind=='Quad':
            self.apply_quad([[x+dx,y+dy] for x,y in base],undo=False)
        elif kind=='Masques':
            self.apply_control([[x+dx,y+dy] for x,y in base])
    def surface_base(self):
        return copy.deepcopy(self.p.mesh_offset if self.edit_mode=='Mesh' else self.control_points())
    def quality_changed(self,*_):
        if self.syncing:return
        p=self.p;p.preview_res=self.pre_size.currentData();p.preview_filter=self.pre_filter.currentData()
        p.preview_aa=self.pre_aa.currentData()
        source=self.sender()
        for x,legacy,current in [('export_filter',self.exp_filter,self.export_filter_row),
                  ('supersample',self.ss,self.export_ss_row),('export_aa',self.exp_aa,self.export_aa_row)]:
            if source in (legacy,current):
                val=source.currentData()
                if val!=getattr(p,x):self.mark_custom();setattr(p,x,val)
        self.sync_export();self.tick()

    def mark_custom(self):
        if self.p.export_pick.name!=CUSTOM:self.p.export_pick=replace(self.p.export_pick,name=CUSTOM)
    def projector_pixels(self):
        from PySide6.QtWidgets import QApplication
        screens=QApplication.screens();i=self.screens.currentIndex()
        if not 0<=i<len(screens):return None
        screen=screens[i];r=screen.geometry();d=screen.devicePixelRatio()
        return round(r.width()*d),round(r.height()*d)
    def sync_export(self):
        from warp_export_settings import output_size
        old=self.syncing;self.syncing=True
        try:
            p=self.p;q=p.export_pick
            for key,b in self.safe_buttons.items():b.setChecked(key==q.name)
            for w,x in [(self.export_size_pick,q.resolution),(self.audio_codec_pick,q.audio_codec),
                        (self.audio_hz,q.sample_rate),(self.audio_channels,q.channels),
                        (self.export_aa_row,p.export_aa),(self.export_filter_row,p.export_filter),(self.export_ss_row,p.supersample),
                        (self.exp_aa,p.export_aa),(self.exp_filter,p.export_filter),(self.ss,p.supersample)]:
                w.setCurrentIndex(w.findData(x))
            self.export_w.setValue(q.width);self.export_h.setValue(q.height)
            self.export_dims.setVisible(q.resolution=='custom')
            self.profile_hint.clear()
            for item in PROFILES[p.profile]:self.profile_hint.addItem(item,item)
            self.profile_hint.setCurrentIndex(max(0,self.profile_hint.findData(q.profile)))
            try:
                w,h=output_size(q,(p.width,p.height),self.projector_pixels())
                self.resolved_size.setText(f'{w} × {h} px')
            except ValueError as e:self.resolved_size.setText(str(e))
            self.sync_export_format()
        finally:self.syncing=old
    def video_audio_changed(self,*_):
        if self.syncing:return
        p=self.p
        p.export_pick=change(p.export_pick,resolution=self.export_size_pick.currentData(),
             width=self.export_w.value(),height=self.export_h.value(),profile=self.profile_hint.currentData(),
             audio_codec=self.audio_codec_pick.currentData(),sample_rate=self.audio_hz.currentData(),
             channels=self.audio_channels.currentData())
        self.sync_export();self.tick()
    def settings_changed(self,*_):
        if self.syncing:return
        p=self.p
        new=dict(bitrate_mode=self.bitrate_mode.currentData(),bitrate=self.bitrate.value(),crf=self.crf.value(),
            audio_bitrate=self.audio_rate.currentData(),audio_copy=self.allow_acopy.isChecked(),direct_copy=self.allow_copy.isChecked(),
            encoder=('Hardware' if self.accel.isChecked() and self.accel.isEnabled() else 'CPU') if self.sender() is self.accel else p.encoder,level=self.level.currentData(),board=self.board_pick.currentData())
        if any(getattr(p,k)!=v for k,v in new.items()):self.mark_custom()
        for k,v in new.items():setattr(p,k,v)
        self.sync_export();self.tick()
    def apply_profile(self,name):
        if name in ('h264','h265'):name=SAFE_HD if name=='h264' else SAFE_UHD
        if name==CUSTOM:self.mark_custom()
        else:
            q,option=preset(name)
            self.p.export_pick=q
            if self.p.audio<0 and self.info and self.info['audio']:
                self.p.audio=0;self.populate_tracks()
            for k,v in option.items():setattr(self.p,k,v)
        self.sync();self.tick()
