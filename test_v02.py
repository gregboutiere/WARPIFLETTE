
"""Acceptance tests for V0.2, deliberately with synthetic media."""
from pathlib import Path
from dataclasses import replace
from fractions import Fraction
import tempfile
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage,QColor
from PySide6.QtTest import QTest
from warp_geometry import identity, validate_mesh, valid_polygon, mask_alpha
from warp_core import Project,Warp,probe,export,nvenc_ready
from warpiflette import Main
from test_warpiflette import make_media, run, wait, verify_clap

def geometry():
    p=Project(width=320,height=180,mesh_on=True,masks_on=True)
    p.mesh_points[1]=[.5,-.10]; p.mesh_points[7]=[.5,1.08]
    p.masks=[dict(points=[[.20,.20],[.40,.20],[.40,.65],[.20,.65]],feather=18,enabled=True,invert=False)]
    p.validate()
    img=QImage(320,180,QImage.Format.Format_RGB888);img.fill(QColor('white'))
    out=QImage(320,180,QImage.Format.Format_RGB888)
    warp=Warp(p,320,180);warp.frame(out,img)
    assert out.pixelColor(96,65).red()<10
    assert 20<out.pixelColor(65,65).red()<245
    assert out.pixelColor(170,65).red()>245
    assert valid_polygon(p.masks[0]['points'])
    p2=replace(p,quad=[[.12,.04],[.90,.12],[.91,.92],[.10,.88]],masks_on=False)
    Warp(p2,320,180).frame(out,img)
    assert out.pixelColor(3,3).red()==0
    assert out.pixelColor(160,90).red()>245
    invalid=identity(3);invalid[4]=[1.46,1.46]
    try:validate_mesh(3,invalid)
    except ValueError:pass
    else:raise AssertionError('Mesh replié accepté')
    mask=p.masks[0]; a=mask_alpha([dict(mask,invert=True)],320,180,320)
    assert a[65,96]>240 and a[65,170]<10
    for n in (2,3,5,9):validate_mesh(n,identity(n))
    return p

def interface(app):
    ui=Main();ui.confirm_leave=lambda:True;ui.autosave=lambda:None;ui.show()
    ui.saves.timeout.disconnect()
    try:
        ui.mute_btn.click();assert ui.mute_btn.isChecked() and ui.audio.isMuted()
        ui.mute_btn.click();assert not ui.mute_btn.isChecked() and not ui.audio.isMuted()
        ui.loop_btn.click();assert ui.player.loops()==1 and not ui.loop_btn.isChecked()
        ui.loop_btn.click();assert ui.player.loops()==-1 and ui.loop_btn.isChecked()
        assert ui.calibration.currentIndex()>0 and ui.bake.text()=='Exporter PNG'
        ui.calibration.setCurrentIndex(0);assert ui.bake.text()=='Exporter MP4'
        ui.calibration.setCurrentIndex(1);assert ui.bake.text()=='Exporter PNG'
        ui.project_btn.click();wait(app,lambda:ui.output.isVisible());assert ui.project_btn.isChecked()
        QTest.keyClick(ui.output,Qt.Key.Key_Escape);assert not ui.output.isVisible() and not ui.project_btn.isChecked()
        ui.mesh_btn.click();assert ui.mesh_btn.isChecked() and ui.edit_mode=='Mesh'
        ui.select_geometry(4);v=ui.p.mesh_points[4][0]
        QTest.keyClick(ui.preview,Qt.Key.Key_Right)
        assert abs(ui.p.mesh_points[4][0]-v-1/ui.p.width)<1e-5
        ui.add_mask();ui.select_geometry(1);v=ui.p.masks[0]['points'][1][1]
        QTest.keyClick(ui.preview,Qt.Key.Key_Down)
        assert abs(ui.p.masks[0]['points'][1][1]-v-1/ui.p.height)<1e-5
        ui.add_vertex();assert len(ui.p.masks[0]['points'])==5
        ui.remove_vertex();assert len(ui.p.masks[0]['points'])==4
        ui.mask_invert.click();assert ui.p.masks[0]['invert']
        ui.apply_profile('h265')
        assert (ui.p.export_pick.resolution,ui.p.bitrate_mode,ui.p.bitrate)==('UHD','CBR',20)
        print('Etats réels, Échap, flèches mesh/masque, sommets et présélections : OK.')
    finally:ui.saves.stop();ui.close();app.processEvents()

def main():
    app=QApplication([])
    pr=geometry()
    interface(app)
    with tempfile.TemporaryDirectory(prefix='warp-v02-') as name:
        d=Path(name);src=d/'ProRes UHD.mov';make_media(src,'3840x2160')
        p=replace(pr,media=str(src),width=1920,height=1080,bitrate_mode='CBR',bitrate=20,export_filter='Bicubique',encoder='Auto')
        f=d/'Projet.warpiflette';p.save(f);assert Project.load(f)==p
        dst=d/'Mapped Full HD.mp4';result=export(p,dst)
        assert result['audio'] and 10<result['video_mbps']<24,result
        pic=run('-ss','0.45','-i',dst,'-frames:v','1','-pix_fmt','rgb24','-f','rawvideo','pipe:1')
        def px(x,y):
            i=(round(y*1080)*1920+round(x*1920))*3
            return pic[i]
        assert px(.30,.35)<15 and px(.50,.40)>230,(px(.30,.35),px(.50,.40))
        verify_clap(dst)
        print('UHD → Full HD, mesh + alpha incorporés, H.264 CBR :',result)
        src2=d/'ProRes FHD.mov';make_media(src2)
        p2=replace(p,media=str(src2),width=3840,height=2160,profile='h265',export_filter='Bilinéaire')
        dst=d/'Mapped UHD.mp4';res=export(p2,dst)
        assert res['audio'] and 5<res['video_mbps']<24,res
        v=probe(dst)['streams'][0];assert (v['width'],v['height'],v['profile'])==(3840,2160,'Main')
        verify_clap(dst)
        print('Full HD → UHD, mesh + alpha, HEVC CBR :',res)
        source=d/'Flux conformes.mp4'
        run('-i',src2,'-vf','scale=320:180','-c:v','libx264','-profile:v','high','-pix_fmt','yuv420p',
            '-c:a','aac','-b:a','192k','-ac','2','-ar','48000',source)
        c=Project(media=str(source),width=320,height=180,audio_copy=True)
        result=export(c,d/'Copie.mp4');assert result['route']=='Copie vidéo',result
        print('Remux des flux conformes :',result)
        if nvenc_ready(replace(c,media=str(src2),width=640,height=360,encoder='NVENC',direct_copy=False)):
            gpu=export(replace(c,media=str(src2),width=640,height=360,encoder='NVENC',direct_copy=False),d/'NVENC.mp4')
            assert gpu['route']=='NVENC';print('NVIDIA réel :',gpu)
    print('V0.2 : recette OK.')

if __name__=='__main__':main()

