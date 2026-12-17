
"""Extra smoke for independent input resolutions with V0.2."""
from tempfile import TemporaryDirectory
from pathlib import Path
from PySide6.QtWidgets import QApplication
from warp_core import Project,export,media_info,probe
from test_warpiflette import run
from PySide6.QtGui import QImage,QColor
from warp_core import Warp
from dataclasses import replace

app=QApplication([])
with TemporaryDirectory(prefix='warp-shapes-') as name:
    root=Path(name)
    for size in ['7680x4320','4096x2160','1080x1920','1080x1080','3840x960']:
        media=root/(size+'.mkv')
        run('-f','lavfi','-i','color=blue:s='+size+':r=25','-frames:v','2','-c:v','ffv1','-threads','2',media)
        d=media_info(media);assert tuple(map(int,size.split('x')))==(d['w'],d['h'])
        out=root/(size+'.mp4')
        result=export(Project(media=str(media),width=640,height=360,mode='Ajuster'),out)
        assert not result['audio']
        print('Entrée',size,'→ 640x360 : OK')
    source=QImage(100,50,QImage.Format.Format_RGB888);source.fill(QColor('white'))
    p=Project(width=160,height=96,quad=[[.17,.12],[.90,.13],[.78,.85],[.12,.84]],export_aa=4)
    for factor in (1,1.5,2):
        out=QImage(160,96,QImage.Format.Format_RGB888)
        Warp(replace(p,supersample=factor),100,50).frame(out,source)
        assert out.pixelColor(0,0).red()==0 and out.pixelColor(80,48).red()==255
        data=bytes(out.constBits())
        assert any(10<x<245 for x in data)
    print('Anticrénelage dans les pixels, dimensions exactes avec supersampling ×1, ×1,5 et ×2 : OK.')

