"""Export report against real generated files and isolated profile decision cases."""
import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import subprocess as sp

from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication, QDialogButtonBox, QMessageBox, QWidget

from warp_core import Project, ff, media_info
from warp_export_settings import SAFE_HD,preset
from warp_quality import export_plan, preflight_text, inspect_export, report_data, confirm_export_plan, show_export_report

app=QApplication([])
parent=QWidget()
with TemporaryDirectory() as work:
    src=Path(work)/'export.mp4'
    sp.run([ff('ffmpeg'),'-hide_banner','-loglevel','error','-f','lavfi','-i','color=blue:s=64x48:r=25',
            '-f','lavfi','-i','sine=frequency=110:sample_rate=48000',
            '-t','1','-c:v','libx264','-threads','1','-profile:v','high','-pix_fmt','yuv420p',
            '-c:a','aac','-ac','2','-b:a','256k',str(src)],check=True)
    info=media_info(src)
    p=Project(media=str(src),width=64,height=48)
    plan=export_plan(p,src,info,interval=(Fraction(1,5),Fraction(4,5)))
    assert plan['frames']==15 and plan['duration']==Fraction(3,5) and plan['free']>0
    pre=preflight_text(plan)
    assert '64 × 48' in pre and '00:00:00.600' in pre and 'CRF' in pre
    with patch.object(QMessageBox,'question',return_value=QMessageBox.StandardButton.Cancel):
        assert not confirm_export_plan(parent,plan)
    plan_full=export_plan(p,src,info)
    report=inspect_export(src,plan_full,{'route':'CPU','frames':25})
    assert '64 × 48' in report and 'AAC' in report and 'H264' in report and 'CPU' in report
    assert 'cohérents sur les champs mesurés' in report,report
    assert 'synchro perceptuelle' in report and 'BrightSign réel' in report
    png=Path(work)/'test.png'
    img=QImage(64,48,QImage.Format.Format_RGB888);img.fill(0xff001122)
    assert img.save(str(png))
    png_plan=export_plan(p,png,None,png=True)
    report=inspect_export(png,png_plan,{'width':64,'height':48,'format':'PNG'})
    assert 'PNG' in report and 'RGB24' in report.upper() and '64 × 48' in report
    assert 'cohérents sur les champs mesurés' in report,report
    dialog=show_export_report(parent,png,report)
    buttons=dialog.findChild(QDialogButtonBox)
    assert {'Ouvrir le fichier','Ouvrir le dossier de destination'}.issubset({b.text() for b in buttons.buttons()})
    dialog.close()
    assert 'indisponible' in inspect_export(png.with_name('absent.png'),png_plan,{})
    selection,settings=preset(SAFE_HD)
    bright_plan=export_plan(Project(export_pick=selection,**settings),src,info)
    good={'format':{'format_name':'mov,mp4'},'streams':[
        dict(codec_type='video',codec_name='h264',profile='High',level=41,width=1920,height=1080,
           avg_frame_rate='25/1',pix_fmt='yuv420p',duration='1.0',nb_frames='25',bit_rate='20100000'),
        dict(codec_type='audio',codec_name='aac',profile='LC',sample_rate='48000',channels=2,
           duration='1.0',bit_rate='246000')]}
    assert 'BrightSign Full HD Safe : champs techniques mesurés cohérents.' in report_data(src,bright_plan,{'frames':25},good)
    good['streams'][0]['pix_fmt']='yuv444p'
    bad=report_data(src,bright_plan,{'frames':25},good)
    assert 'BrightSign Full HD Safe : écart technique' in bad and 'YUV 4:2:0' in bad,bad
print('Export qualité : estimation, MP4/AAC, PNG, écarts BrightSign et actions Qt OK.')

