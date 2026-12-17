"""Precision controls operate in projected canvas coordinates without touching the camera."""
import copy
import math
from PySide6.QtCore import QPointF
from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QDoubleSpinBox,
    QFormLayout, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QScrollArea,
    QVBoxLayout, QWidget)
from PySide6.QtCore import Qt
from warp_geometry import valid_polygon, validate_mesh


def validate_point_locks(project):
    locks = project.point_locks
    if type(locks) is not dict:
        raise ValueError('Verrous de points invalides.')
    lengths = {'Quad': 4, 'Mesh': project.mesh_n**2}
    lengths.update({f'Mask:{i}': len(mask['points']) for i, mask in enumerate(project.masks)})
    for name, indices in locks.items():
        if (name not in lengths or type(indices) is not list
                or any(type(i) is not int or not 0 <= i < lengths[name] for i in indices)
                or len(set(indices)) != len(indices)):
            raise ValueError('Indices de points verrouillés invalides.')


def reflect_order(kind, count, axis):
    if kind == 'Quad':
        return [1, 0, 3, 2] if axis == 0 else [3, 2, 1, 0]
    if kind == 'Mesh':
        n = math.isqrt(count)
        return [j*n + n-1-i if axis == 0 else (n-1-j)*n+i
                for j in range(n) for i in range(n)]
    return list(range(count))


def update_point_locks(locks, kind, index, mask_index=0):
    out = {}
    for key, values in locks.items():
        if kind == 'reset_mesh' and key == 'Mesh':
            continue
        if key.startswith('Mask:'):
            mask = int(key[5:])
            if kind == 'delete_mask':
                if mask == index:
                    continue
                key = f'Mask:{mask-(mask>index)}'
            if mask == mask_index:
                if kind == 'insert_vertex':
                    values = [i+(i>=index) for i in values]
                elif kind == 'delete_vertex':
                    values = [i-(i>index) for i in values if i != index]
        if values:
            out[key] = list(values)
    return out


def quad_snap(x,y,width,height,device_ratio=1.,center=False):
    """Snap a point in normalized canvas coordinates, using physical screen pixels."""
    if width<=0 or height<=0 or device_ratio<=0:return x,y,None
    w,h=width*device_ratio,height*device_ratio
    tx=min((0.,1.),key=lambda a:abs(x-a))
    ty=min((0.,1.),key=lambda a:abs(y-a))
    dx,dy=abs(x-tx)*w,abs(y-ty)*h
    radius=10.
    if dx*dx+dy*dy<=radius*radius+1e-8:return tx,ty,('corner',tx,ty)
    edges=[]
    if 0<=y<=1 and dx<=radius+1e-9:edges.append((dx,'x',tx))
    if 0<=x<=1 and dy<=radius+1e-9:edges.append((dy,'y',ty))
    if edges:
        _,axis,target=min(edges)
        return (target,y,('x',target,y)) if axis=='x' else (x,target,('y',x,target))
    if center and 0<=x<=1 and 0<=y<=1:
        cx,cy=abs(x-.5)*w,abs(y-.5)*h
        if cx<=radius and cy<=radius:return .5,.5,('corner',.5,.5)
        if cx<=radius:return .5,y,('x',.5,y)
        if cy<=radius:return x,.5,('y',x,.5)
    return x,y,None


class PrecisionControls:
    def setup_precision(self, tabs):
        panel = QWidget()
        scroll = QScrollArea(); scroll.setWidgetResizable(True); scroll.setWidget(panel)
        tabs.addTab(scroll, 'Précision')
        form = QFormLayout(panel)
        hint = QLabel('Agit sur l’outil sélectionné : Quad, Mesh ou masque. Les flèches restent réservées au mapping.')
        hint.setWordWrap(True); form.addRow(hint)
        self.snap_btn = QCheckBox('Magnétisme de précision : bords et axes')
        self.snap_btn.setToolTip('Mesh, masques et déplacement de surface. Ajoute les axes centraux aux sommets du Quad quand leur aimant est activé.')
        form.addRow(self.snap_btn)
        self.lock_btn = QCheckBox('Verrouiller le point sélectionné')
        self.lock_btn.clicked.connect(self.precision_toggle_lock)
        form.addRow(self.lock_btn)
        for pair in [
            [('Aligner horizontalement…', lambda: self.precision_choose_align(1)),
             ('Aligner verticalement…', lambda: self.precision_choose_align(0))],
            [('Centrer', lambda: self.precision_transform('center'))],
            [('Retourner H', lambda: self.precision_transform('flip_x')),
             ('Retourner V', lambda: self.precision_transform('flip_y'))],
        ]:
            row = QHBoxLayout()
            for title, action in pair: row.addWidget(self.button(title,action))
            form.addRow(row)
        self.precision_degrees = QDoubleSpinBox(); self.precision_degrees.setRange(-360,360)
        self.precision_degrees.setSuffix(' °')
        self.precision_scale = QDoubleSpinBox(); self.precision_scale.setRange(1,1000)
        self.precision_scale.setValue(100); self.precision_scale.setSuffix(' %')
        form.addRow('Rotation',self.precision_degrees);form.addRow('Échelle',self.precision_scale)
        form.addRow(self.button('Appliquer rotation / échelle',lambda: self.precision_transform('trs')))
        self.sync_precision()

    def precision_key(self):
        return f'Mask:{self.mask_index}' if self.edit_mode == 'Masques' else self.edit_mode

    def precision_locked_indices(self):
        return self.p.point_locks.get(self.precision_key(), [])

    def precision_lock(self,index):
        return index in self.precision_locked_indices()

    def precision_reindex(self,kind,index=0):
        self.p.point_locks=update_point_locks(self.p.point_locks,kind,index,self.mask_index)
        self.sync_precision()

    def sync_precision(self):
        if not hasattr(self,'lock_btn'): return
        points=self.control_points()
        self.lock_btn.setEnabled(bool(points))
        self.lock_btn.setChecked(bool(points and self.precision_lock(self.selected_geometry())))

    def precision_toggle_lock(self, enabled):
        if not self.control_points(): return
        i=self.selected_geometry(); key=self.precision_key()
        values=set(self.precision_locked_indices())
        if (i in values) == enabled: return
        self.remember()
        if enabled: values.add(i)
        else: values.discard(i)
        if values: self.p.point_locks[key]=sorted(values)
        else: self.p.point_locks.pop(key,None)
        self.sync_precision(); self.tick()

    def precision_guard(self, points, kind=None):
        current=self.p.quad if kind=='Quad' else self.control_points()
        locks=self.p.point_locks.get('Quad',[]) if kind=='Quad' else self.precision_locked_indices()
        for i in locks:
            if i>=len(points) or any(abs(a-b)>1e-10 for a,b in zip(points[i],current[i])):
                self.statusBar().showMessage('Modification refusée : un point est verrouillé.',2500)
                return False
        return True

    def precision_snap(self,x,y):
        if not getattr(self,'snap_btn',None) or not self.snap_btn.isChecked(): return x,y
        area=self.preview.area()
        def snap(v,length):
            nearest=min((0.,.5,1.),key=lambda q: abs(q-v))
            return nearest if abs(nearest-v)*length<=9 else v
        return snap(x,area.width()),snap(y,area.height())

    def precision_snap_delta(self,dx,dy):
        if not getattr(self,'snap_btn',None) or not self.snap_btn.isChecked(): return dx,dy
        points=self.precision_projected()
        if not points:return dx,dy
        area=self.preview.area()
        def adjust(values,delta,length):
            lo,hi=min(values),max(values)
            anchors=(lo,hi,(lo+hi)*.5)
            diffs=[target-(value+delta) for value in anchors for target in (0.,.5,1.)]
            correction=min(diffs,key=abs)
            return delta+correction if abs(correction)*length<=9 else delta
        # The drag origin is frozen by the caller; derive snap candidates from that origin
        # if a mouse press captured it, rather than from the temporarily translated surface.
        origin=getattr(self,'precision_drag_origin',None)
        if origin is not None:points=origin
        x,y=zip(*points)
        return adjust(x,dx,area.width()),adjust(y,dy,area.height())

    def precision_projected(self):
        return [(p.x(),p.y()) for p in self.display_points()]

    def precision_locals(self,points):
        if self.edit_mode != 'Mesh':return [list(p) for p in points]
        inverse=self.homography(True)
        offset=QPointF(*self.p.mesh_offset)
        mapped=[inverse.map(QPointF(*p)-offset) for p in points]
        return [[p.x(),p.y()] for p in mapped]

    def precision_apply(self,projected,flip_axis=None):
        from warp_core import valid_quad  # Avoid a cycle with project validation.
        local=self.precision_locals(projected)
        kind=self.edit_mode
        if not self.precision_guard(local):
            return False
        do_flip=flip_axis is not None and kind != 'Masques'
        if do_flip and self.precision_locked_indices():
            self.statusBar().showMessage('Déverrouille les points avant de retourner la surface.',2500)
            return False
        try:
            if kind=='Quad' and not valid_quad(local):
                raise ValueError('Quad croisé ou trop aplati.')
            if kind=='Mesh':
                validate_mesh(self.p.mesh_n,local)
            if kind=='Masques' and not valid_polygon(local):
                raise ValueError('Polygone croisé ou trop petit.')
            # Flipping a Quad changes the chart in which its Mesh is stored.
            # Reflect and reverse the mesh chart so the deformed shape follows the Quad.
            mesh=None
            if do_flip and kind=='Quad':
                if self.p.point_locks.get('Mesh'):
                    raise ValueError('Déverrouille les points du Mesh avant de retourner le Quad.')
                old=self.p.mesh_points
                mesh=[list(old[i]) for i in reflect_order('Mesh',len(old),flip_axis)]
                for p in mesh:p[flip_axis]=1-p[flip_axis]
                validate_mesh(self.p.mesh_n,mesh)
        except ValueError as exc:
            self.statusBar().showMessage(str(exc),3000); return False
        if local==self.control_points() and not do_flip:return False
        self.remember()
        if kind=='Quad': self.p.quad=local
        elif kind=='Mesh': self.p.mesh_points=local
        elif self.mask_obj(): self.mask_obj()['points']=local
        if mesh is not None:
            self.p.mesh_points=mesh
            self.p.mesh_offset[flip_axis]*=-1
        if do_flip:
            attr='flip_x' if flip_axis==0 else 'flip_y'
            setattr(self.p,attr,not getattr(self.p,attr))
        self.sync(); self.tick()
        return True

    def precision_choose_align(self,axis):
        points=self.control_points()
        if len(points)<2: return
        dialog=QDialog(self);dialog.setWindowTitle('Aligner les points')
        layout=QVBoxLayout(dialog);layout.addWidget(QLabel('Coche au moins deux points. Un point verrouillé sert de repère.'))
        pick=QListWidget();layout.addWidget(pick)
        for i in range(len(points)):
            item=QListWidgetItem(f'Point {i+1}'+(' (verrouillé)' if self.precision_lock(i) else ''),pick)
            item.setFlags(item.flags()|Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked if i==self.selected_geometry() else Qt.CheckState.Unchecked)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dialog.accept);buttons.rejected.connect(dialog.reject);layout.addWidget(buttons)
        if dialog.exec():
            selected=[i for i in range(pick.count()) if pick.item(i).checkState()==Qt.CheckState.Checked]
            self.precision_align(selected,axis)

    def precision_align(self,indices,axis):
        points=self.precision_projected()
        indices=sorted(set(indices))
        if len(indices)<2 or indices[0]<0 or indices[-1]>=len(points) or axis not in (0,1):
            self.statusBar().showMessage('Sélectionne au moins deux points pour les aligner.',2500)
            return False
        fixed=[i for i in indices if self.precision_lock(i)]
        pos=points[fixed[0]][axis] if fixed else sum(points[i][axis] for i in indices)/len(indices)
        output=[list(p) for p in points]
        for i in indices:output[i][axis]=pos
        return self.precision_apply(output)

    def precision_transform(self,action,degrees=None,percent=None):
        points=self.precision_projected()
        if not points:return False
        min_x=min(p[0] for p in points);max_x=max(p[0] for p in points)
        min_y=min(p[1] for p in points);max_y=max(p[1] for p in points)
        cx,cy=(min_x+max_x)*.5,(min_y+max_y)*.5
        if action=='center':
            # Use the established offset representation for Mesh translations.
            if self.edit_mode=='Mesh':
                offset=[self.p.mesh_offset[0]+.5-cx,self.p.mesh_offset[1]+.5-cy]
                if max(map(abs,offset))>4 or offset==self.p.mesh_offset:return False
                if self.precision_locked_indices():
                    self.statusBar().showMessage('Déverrouille les points avant de centrer le Mesh.',2500);return False
                self.remember();self.p.mesh_offset=offset;self.sync();self.tick();return True
            return self.precision_apply([(x+.5-cx,y+.5-cy) for x,y in points])
        if action in ('flip_x','flip_y'):
            axis=int(action=='flip_y')
            reflected=[(2*cx-x,y) if axis==0 else (x,2*cy-y) for x,y in points]
            order=reflect_order(self.edit_mode,len(points),axis)
            return self.precision_apply([reflected[i] for i in order],axis)
        if action!='trs':return False
        d=self.precision_degrees.value() if degrees is None else degrees
        s=(self.precision_scale.value() if percent is None else percent)/100
        if not (math.isfinite(d) and math.isfinite(s) and 0.01<=s<=10):
            return False
        if d%360==0 and s==1:return False
        c,k=math.cos(math.radians(d))*s,math.sin(math.radians(d))*s
        w,h=self.p.width,self.p.height
        transformed=[]
        for x,y in points:
            u,v=(x-cx)*w,(y-cy)*h
            transformed.append((cx+(c*u-k*v)/w,cy+(k*u+c*v)/h))
        return self.precision_apply(transformed)

