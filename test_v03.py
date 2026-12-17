
"""Windows acceptance for the V0.3 candidate, synthetic media only."""
import os,tempfile,copy
from pathlib import Path
from PySide6.QtCore import QPointF,Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from warpiflette import Main
from warp_core import Project,export,probe
from warp_export_settings import SAFE_HD,SAFE_UHD,CUSTOM,ExportSelection
from test_warpiflette import make_media,verify_clap,run

L=Qt.MouseButton.LeftButton
def drag(w,a,b):
    QTest.mousePress(w,L,pos=a.toPoint())
    QTest.mouseMove(w,b.toPoint(),20)
    QTest.mouseRelease(w,L,pos=b.toPoint())

def test_ui(app):
    ui=Main();ui.confirm_leave=lambda:True;ui.autosave=lambda:None;ui.show();app.processEvents();ui.saves.timeout.disconnect()
    try:
        assert ui.calibration.currentText()=='Grille géométrique' and ui.edit_mode=='Quad'
        q=copy.deepcopy(ui.p.quad); wh=(ui.p.width,ui.p.height)
        ui.apply_profile(SAFE_UHD); assert ui.safe_buttons[SAFE_UHD].isChecked()
        assert ui.resolved_size.text()=='3840 × 2160 px'
        ui.export_size_pick.setCurrentIndex(ui.export_size_pick.findData('WUXGA'))
        assert ui.safe_buttons[CUSTOM].isChecked() and ui.p.bitrate==20 and ui.p.profile=='h265'
        assert (ui.p.width,ui.p.height)==wh and ui.p.quad==q
        ui.apply_profile(SAFE_HD);assert ui.resolved_size.text()=='1920 × 1080 px'
        assert ui.safe_buttons[SAFE_HD].isChecked()
        area=ui.preview.area();pt=area.center()+QPointF(26,22)
        drag(ui.preview,pt,pt+QPointF(31,11))
        new=ui.p.quad;assert new!=q
        assert all(abs((b[0]-a[0])-(new[0][0]-q[0][0]))<1e-8 for a,b in zip(q,new))
        QTest.keyClick(ui.preview,Qt.Key.Key_Right)
        assert ui.p.quad[0][0]>new[0][0]
        ui.history(False);ui.history(False);assert ui.p.quad==q
        ui.mesh_btn.click();old=copy.deepcopy(ui.p.mesh_points)
        area=ui.preview.area();pt=area.center()+QPointF(35,25)
        drag(ui.preview,pt,pt+QPointF(40,16))
        assert ui.p.mesh_points==old and ui.p.mesh_offset!=[0.,0.]
        ui.history(False);assert ui.p.mesh_offset==[0.,0.]
        ui.add_mask();ui.add_mask()
        ui.p.masks[1]['points']=[[.60,.55],[.8,.55],[.8,.74],[.60,.74]]
        ui.sync_advanced();ui.tick()
        area=ui.preview.area(); poly=ui.preview.screen_masks(area)
        c=QPointF(sum(x for x,y in poly[0])/4,sum(y for x,y in poly[0])/4)
        other=copy.deepcopy(ui.p.masks[1]);orig=copy.deepcopy(ui.p.masks[0])
        drag(ui.preview,c,c+QPointF(40,20))
        assert ui.mask_index==0 and ui.p.masks[1]==other and ui.p.masks[0]!=orig
        ui.history(False);assert ui.p.masks[0]==orig
        v0=QPointF(*ui.preview.screen_masks(area)[0][0])
        drag(ui.preview,v0,v0+QPointF(-20,-10))
        assert ui.p.masks[0]['points'][0]!=orig['points'][0]
        assert ui.p.masks[0]['points'][1:]==orig['points'][1:]
        QTest.keyClick(ui.preview,Qt.Key.Key_Right)
        ui.add_vertex();assert len(ui.p.masks[0]['points'])==5
        ui.remove_vertex();assert len(ui.p.masks[0]['points'])==4
        from warp_mask_edit import handles
        ps=ui.preview.screen_masks(area)[0]
        scale=QPointF(*handles(ps)['scale'])
        before=copy.deepcopy(ui.p.masks[0]['points'])
        drag(ui.preview,scale,scale+QPointF(24,22))
        assert before!=ui.p.masks[0]['points']
        ps=ui.preview.screen_masks(area)[0]
        rotate=QPointF(*handles(ps)['rotate'])
        before=copy.deepcopy(ui.p.masks[0]['points'])
        drag(ui.preview,rotate,rotate+QPointF(33,8))
        assert before!=ui.p.masks[0]['points']
        print('Presets, sortie indépendante, souris Quad / Mesh / Masque, échelle, rotation, clavier et historique : OK.')
    finally:ui.saves.stop();ui.close();app.processEvents()

def test_export():
    with tempfile.TemporaryDirectory(prefix='warp-v03-export-') as name:
        d=Path(name);src=d/'Master.mov';make_media(src)
        selection=ExportSelection(resolution='custom',width=1920,height=1200)
        p=Project(media=str(src),width=1920,height=1080,export_pick=selection,
                  quad=[[.05,.02],[.95,.02],[.95,.96],[.05,.96]])
        out=d/'WUXGA.mp4';result=export(p,out)
        v=probe(out)['streams'][0];assert(v['width'],v['height'])==(1920,1200) and result['audio']
        verify_clap(out)
        raw=run('-ss','0.45','-i',out,'-frames:v','1','-pix_fmt','rgb24','-f','rawvideo','pipe:1')
        def pixel(x,y):return raw[(y*1920+x)*3]
        assert pixel(960,10)<12 and pixel(960,1190)<12 and pixel(960,600)>235
        print('Export 1920 × 1200 : mapping non étiré, bandes noires, son calé.')

if __name__=='__main__':
    app=QApplication([])
    test_ui(app);test_export()

