"""Identification mire: measured geometry, RGB and gray ramps, output and clock."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from PySide6.QtCore import QRectF
from PySide6.QtGui import QImage,QPainter
from PySide6.QtWidgets import QApplication
from warp_v1_patterns import IDENTIFICATION, _layout, pattern_image, _col_name
from warp_png import export_pattern_png
from warp_core import Project
from dataclasses import replace

def render(w,h,title='Alignement scène',clock='17/12/2026 · 17:55:03'):
    return pattern_image(w,h,IDENTIFICATION,title=title,canvas_size=(w,h),output_size=(w,h),clock=clock)

def test_geometry(w,h):
    img=render(w,h)
    u,stack,frame,header,footer,grid,nx,ny,cell,cx,cy,r=_layout(w,h)
    assert abs(grid.width()/nx-grid.height()/ny)<1e-8
    for ring in (1,.72,.44):
        for center,horiz in (((cx+ring*r,cy),True),((cx,cy+ring*r),False)):
            x,y=map(round,center)
            values=[]
            for d in range(-2,3):
                c=img.pixelColor(x+d if horiz else x,y if horiz else y+d)
                values.append(c.blue())
            assert max(values)>170,(w,h,ring,center,values)
    radius=min(grid.width(),grid.height())*.415
    assert radius==r and nx>=1 and ny>=1
    assert _col_name(0)=='A' and _col_name(25)=='Z' and _col_name(26)=='AA'
    x1=frame.left()+u*.024;x2=frame.right()-u*.024
    bottom=frame.bottom()-footer+u*.010
    cols=2 if stack else 4
    bw=(x2-x1-(cols-1)*u*.019)/cols
    for i in range(4):
        x=x1+(i%cols)*(bw+u*.019)
        y=round(bottom+u*(.016+.026+.010+(i//cols)*.064))
        a=img.pixelColor(round(x+bw*.24),y)
        b=img.pixelColor(round(x+bw*.76),y)
        ac,bc=a.getRgb()[:3],b.getRgb()[:3]
        if i<3:
            assert bc[i]>ac[i]+85 and all(bc[c]<4 for c in range(3) if c!=i),(i,ac,bc)
        else:
            assert len(set(bc))==1 and bc[0]>ac[0]+85,(ac,bc)
    return img

def main():
    app=QApplication([])
    images=[test_geometry(*size) for size in [(1920,1080),(1080,1920),(2560,720),(1024,1024)]]
    assert render(640,450,'Premier')!=render(640,450,'Second')
    assert render(640,450,clock='17:01:01')!=render(640,450,clock='17:01:02')
    p=Project(width=480,height=640,quad=[[.08,.12],[.92,.1],[.85,.88],[.12,.91]])
    p.export_pick=replace(p.export_pick,resolution='canvas')
    with TemporaryDirectory() as d:
        path=Path(d)/'mire.png'
        output=export_pattern_png(p,path,IDENTIFICATION,'Scène','17/12/2026 · 17:55:03')
        image=QImage(str(path))
        assert output['width']==480 and output['height']==640
        assert image.pixelColor(4,4).name()=='#000000'
    if os.environ.get('WARPIFLETTE_MIRE_CHECK'):
        sheet=QImage(1250,710,QImage.Format.Format_RGB32);sheet.fill(0xff1b1b1d)
        p=QPainter(sheet)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform,True)
        p.drawImage(QRectF(18,18,800,450),images[0])
        p.drawImage(QRectF(840,18,387,688),images[1])
        p.drawImage(QRectF(18,482,800,225),images[2])
        p.end()
        assert sheet.save(os.environ['WARPIFLETTE_MIRE_CHECK'])
    print('Mire pro : cercles et carrés, 4 ratios, rampes RVB/gris, texte/heure, PNG mappé natif : OK.')

if __name__=='__main__':main()
