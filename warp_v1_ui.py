"""Show controls and portable calibration library."""
import os
from pathlib import Path
from PySide6.QtCore import QStandardPaths, QTimer
from PySide6.QtWidgets import (QColorDialog,QComboBox,QDoubleSpinBox,QFileDialog,QFormLayout,
    QInputDialog,QLabel,QLineEdit,QMessageBox,QScrollArea,QWidget)
from warp_v1_calibration import load_calibration, save_calibration, apply_calibration, duplicate_calibration
from warp_v1_color import DEFAULT_COLOR


class ShowControls:
    def setup_mire(self, form):
        self.mire_name=QLineEdit('Test projection')
        self.mire_name.setMaxLength(80)
        self.mire_name.setToolTip('Nom affiché sur la mire d’identification')
        self.mire_name.textChanged.connect(self.mire_visual_changed)
        form.addRow('Nom du test',self.mire_name)
        self.mire_name_label=form.labelForField(self.mire_name)
        self.mire_name.hide();self.mire_name_label.hide()
        self.mire_clock=''
        self.mire_timer=QTimer(self)
        self.mire_timer.setInterval(200)
        self.mire_timer.timeout.connect(self.refresh_mire_clock)

    def mire_visual_changed(self,*_):
        self.preview.update()
        if self.output.isVisible():self.output.update()

    def toggle_blackout(self):
        self.output.update()
        if self.output.isVisible():self.output.repaint()
        self.statusBar().showMessage('Blackout actif · lecture inchangée' if self.blackout_btn.isChecked() else 'Blackout désactivé',3500)

    def setup_show_controls(self,tabs):
        sc=QScrollArea();sc.setWidgetResizable(True);page=QWidget();sc.setWidget(page)
        tabs.addTab(sc,'Étalonnage');form=QFormLayout(page)
        color_desc=QLabel('Couleur du média · −100 à +100');form.addRow(color_desc)
        self.grade={}
        for key,label in (('brightness','Luminosité'),('contrast','Contraste'),('gamma','Gamma'),
                          ('saturation','Saturation'),('temperature','Température'),('tint','Teinte')):
            w=QDoubleSpinBox();w.setRange(-100,100);w.setDecimals(1);w.setSingleStep(1);w.setKeyboardTracking(False)
            w.valueChanged.connect(lambda value,k=key:self.set_grade(k,value))
            self.grade[key]=w;form.addRow(label,w)
        form.addRow(self.button('Réinitialiser la couleur',self.reset_grade))
        self.cal_library=QComboBox();form.addRow('Calibration',self.cal_library)
        for label,fun in [('Enregistrer une calibration…',self.library_save),('Charger la sélection',self.library_apply),
                          ('Dupliquer la sélection…',self.library_duplicate),('Importer un JSON…',self.library_import),
                          ('Exporter la sélection en JSON…',self.library_export)]:
            form.addRow(self.button(label,fun))
        self.library_refresh()

    def sync_show_controls(self):
        if not hasattr(self,'grade'):return
        for key,w in self.grade.items():
            w.blockSignals(True);w.setValue(self.p.color.get(key,0));w.blockSignals(False)

    def set_grade(self,key,value):
        if self.p.color.get(key,0)!=value:
            self.remember();self.p.color=dict(self.p.color,**{key:value});self.tick()

    def reset_grade(self):
        if any(self.p.color.values()):
            self.remember();self.p.color=dict(DEFAULT_COLOR);self.sync_show_controls();self.tick()

    def library_dir(self):
        root=QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation)
        return Path(root)/'calibrations'

    def library_refresh(self,selected=None):
        self.cal_library.clear()
        for path in sorted(self.library_dir().glob('*.json')):
            try:name,_=load_calibration(path)
            except (OSError,ValueError,TypeError):continue
            self.cal_library.addItem(name,str(path))
        if selected:
            i=self.cal_library.findData(str(selected))
            if i>=0:self.cal_library.setCurrentIndex(i)

    def library_name(self):
        name,ok=QInputDialog.getText(self,'Calibration','Nom de la calibration')
        return name.strip() if ok else ''

    def library_dest(self):
        from uuid import uuid4
        root=self.library_dir();root.mkdir(parents=True,exist_ok=True)
        return root/(uuid4().hex+'.json')

    def library_save(self):
        name=self.library_name()
        if not name:return
        try:
            path=self.library_dest();save_calibration(path,name,self.p);self.library_refresh(path)
        except (OSError,ValueError,TypeError) as e:self.fail(e)

    def library_apply(self):
        source=self.cal_library.currentData()
        if not source:return
        try:
            name,data=load_calibration(source)
            updated=apply_calibration(self.p,data)
            self.remember();self.p=updated;self.sync();self.tick()
            self.statusBar().showMessage('Calibration chargée : '+name,4000)
        except (OSError,ValueError,TypeError) as e:self.fail(e)

    def library_duplicate(self):
        source=self.cal_library.currentData()
        if not source:return
        name=self.library_name()
        if not name:return
        try:
            path=self.library_dest();duplicate_calibration(source,path,name);self.library_refresh(path)
        except (OSError,ValueError,TypeError) as e:self.fail(e)

    def library_import(self):
        source,_=QFileDialog.getOpenFileName(self,'Importer une calibration','','Calibration JSON (*.json)')
        if not source:return
        try:
            name,data=load_calibration(source);apply_calibration(self.p,data)
            path=self.library_dest();duplicate_calibration(source,path,name);self.library_refresh(path)
        except (OSError,ValueError,TypeError) as e:self.fail(e)

    def library_export(self):
        source=self.cal_library.currentData()
        if not source:return
        try:
            name,_=load_calibration(source)
            target,_=QFileDialog.getSaveFileName(self,'Exporter la calibration','Calibration.json','Calibration JSON (*.json)',options=QFileDialog.Option.DontConfirmOverwrite)
            if not target:return
            path=Path(target)
            if path.suffix.casefold()!='.json':path=path.with_suffix('.json')
            exists=path.exists()
            if exists and QMessageBox.question(self,'Remplacer la calibration ?',str(path))!=QMessageBox.StandardButton.Yes:return
            duplicate_calibration(source,path,name,overwrite=exists)
        except (OSError,ValueError,TypeError) as e:self.fail(e)
