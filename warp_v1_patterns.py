"""Pixel-precise calibration sources shared by mapped and unmapped display."""
from functools import lru_cache
from pathlib import Path
import os
from math import gcd

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QFontMetrics, QGuiApplication, QImage, QLinearGradient, QPainter, QPen

GRID = 'Grille géométrique'
IDENTIFICATION = 'Mire d’identification'
PATTERNS = (GRID, 'Damier', 'Cercles concentriques',
            'Barres de couleurs', 'Dégradés de gris', 'Fond blanc', 'Fond noir', IDENTIFICATION)
_LEGACY_MARKERS = 'Repères centraux et périphériques'

def pattern_image(width,height,kind,color='#ffffff',thickness=1,density=12, title='', output_size=None, clock='', canvas_size=None):
    """Density is the subdivisions across the shorter side; spacing is min(w,h)/density.
    QColor or any QColor-accepted named/hex color is accepted. Cached images are copy-on-write.
    """
    if type(width) is not int or type(height) is not int or not (1<=width<=8192 and 1<=height<=8192):
        raise ValueError('Dimensions de mire invalides.')
    ink=QColor(color)
    if kind=='Grille':kind=GRID
    if kind not in (*PATTERNS,_LEGACY_MARKERS) or not ink.isValid() or not (1<=thickness<=32 and 2<=density<=64):
        raise ValueError('Réglages de mire invalides.')
    if kind!=IDENTIFICATION:
        return QImage(_pattern(width,height,kind,ink.name(QColor.NameFormat.HexArgb),int(thickness),int(density)))
    dims=tuple(output_size) if output_size is not None else (width,height)
    canvas=tuple(canvas_size) if canvas_size is not None else (width,height)
    if any(len(pair)!=2 or any(type(n) is not int or n<1 for n in pair) for pair in (dims,canvas)):
        raise ValueError('Résolution de mire invalide.')
    return _identification(width,height,str(title).strip()[:80],canvas,dims,str(clock).strip()[:80])


@lru_cache(maxsize=2)
def _pattern(w,h,kind,color,thickness,density):
    img=QImage(w,h,QImage.Format.Format_RGB32)
    img.fill(Qt.GlobalColor.white if kind=='Fond blanc' else Qt.GlobalColor.black)
    if kind in ('Fond blanc','Fond noir'):
        return img
    ink=QColor(color)
    p=QPainter(img)
    try:
        p.setPen(QPen(ink,thickness))
        step=max(1.,min(w,h)/density)
        cx,cy=w//2,h//2
        if kind==GRID:
            for k in range(-int(cx/step),int((w-1-cx)/step)+1):
                x=round(cx+k*step)
                p.drawLine(x,0,x,h-1)
            for k in range(-int(cy/step),int((h-1-cy)/step)+1):
                y=round(cy+k*step)
                p.drawLine(0,y,w-1,y)
        elif kind=='Damier':
            for row in range(int(h/step)+1):
                for col in range(row%2,int(w/step)+1,2):
                    x,x1=round(col*step),round((col+1)*step)
                    y,y1=round(row*step),round((row+1)*step)
                    p.fillRect(x,y,x1-x,y1-y,ink)
        elif kind=='Cercles concentriques':
            p.setRenderHint(QPainter.RenderHint.Antialiasing,True)
            for k in range(1,density+1):
                radius=step*k/2
                p.drawEllipse(QRectF(cx-radius,cy-radius,2*radius,2*radius))
        elif kind==_LEGACY_MARKERS:
            r=max(2,round(step/2))
            margin=max(r+thickness,round(step))
            p.drawRect(thickness//2,thickness//2,max(0,w-thickness),max(0,h-thickness))
            for x,y in {(cx,cy),(cx,margin),(cx,h-1-margin),(margin,cy),(w-1-margin,cy),
                        (margin,margin),(margin,h-1-margin),(w-1-margin,margin),(w-1-margin,h-1-margin)}:
                p.drawLine(x-r,y,x+r,y)
                p.drawLine(x,y-r,x,y+r)
        elif kind=='Barres de couleurs':
            colors=('#ffffff','#ffff00','#00ffff','#00ff00','#ff00ff','#ff0000','#0000ff','#000000')
            for i,bar in enumerate(colors):
                x,x1=w*i//len(colors),w*(i+1)//len(colors)
                p.fillRect(x,0,x1-x,h,QColor(bar))
        else:
            grad=QLinearGradient(0,0,w,0)
            grad.setColorAt(0,Qt.GlobalColor.black)
            grad.setColorAt(1,Qt.GlobalColor.white)
            mid=h//2
            p.fillRect(QRectF(0,0,w,mid),grad)
            for i in range(density):
                tone=round(255*i/(density-1))
                x,x1=w*i//density,w*(i+1)//density
                p.fillRect(x,mid,x1-x,h-mid,QColor(tone,tone,tone))
    finally:
        p.end()
    return img

def ensure_pattern_fonts():
    if QGuiApplication.instance() is None or QFontDatabase.families():return
    windir=os.environ.get('WINDIR')
    fonts=([Path(windir)/'Fonts'/'segoeui.ttf'] if windir else [])+[
        Path('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'),
        Path('/usr/share/fonts/dejavu-sans-fonts/DejaVuSans.ttf')]
    for path in fonts:
        if path.is_file() and QFontDatabase.addApplicationFont(str(path))>=0:return


# Restrained monochrome geometry; the accent and ramps are isolated test references.
BG='#101319'
GRID_TONE='#647182'
RING_TONE='#d7e2ee'
ACCENT='#ffae70'
TEXT='#f2f5fa'
MUTED='#b3c0d0'


def _layout(w,h):
    u=min(w,h); stack=w/h<.96
    frame=QRectF(u*.029,u*.029,w-u*.058,h-u*.058)
    header_h=u*(.178 if stack else .140)
    footer_h=u*(.219 if stack else .152)
    body=QRectF(frame.left()+u*.052,frame.top()+header_h+u*.026,
               max(1,frame.width()-u*.104),max(1,frame.height()-header_h-footer_h-u*.044))
    # True squares and circle radii in source pixels, including extreme aspect ratios.
    cell=max(1.,min(body.width(),body.height())/8,body.width()/32,body.height()/32)
    cols=max(1,int(body.width()/cell));rows=max(1,int(body.height()/cell))
    grid=QRectF(body.center().x()-cols*cell/2,body.center().y()-rows*cell/2,cols*cell,rows*cell)
    cx,cy=grid.center().x(),grid.center().y()
    radius=min(grid.width(),grid.height())*.415
    return u,stack,frame,header_h,footer_h,grid,cols,rows,cell,cx,cy,radius


def _text(p,rect,value,size,color=TEXT,bold=False,align=Qt.AlignmentFlag.AlignLeft,elide=True):
    font=QFont()
    font.setBold(bold);font.setPixelSize(max(1,round(size)))
    if elide and rect.width()>=1:
        value=QFontMetrics(font).elidedText(value,Qt.TextElideMode.ElideRight,int(rect.width()))
    p.setPen(QColor(color));p.setFont(font)
    p.drawText(rect,align|Qt.AlignmentFlag.AlignVCenter,value)


def _col_name(i):
    name=''
    while i>=0:
        name=chr(65+i%26)+name
        i=i//26-1
    return name


@lru_cache(maxsize=2)
def _identification_base(w,h):
    u,stack,frame,header_h,footer_h,g,nx,ny,cell,cx,cy,r=_layout(w,h)
    im=QImage(w,h,QImage.Format.Format_RGB32)
    if im.isNull():raise MemoryError('Impossible d’allouer la mire.')
    im.fill(QColor(BG))
    painter=QPainter(im)
    try:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing,True)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        def pen(tone,thickness):
            painter.setPen(QPen(QColor(tone),max(1.,u*thickness)))
        def line(x1,y1,x2,y2):
            painter.drawLine(QPointF(x1,y1),QPointF(x2,y2))
        pen(MUTED,.0018);painter.drawRect(frame)
        pen(GRID_TONE,.0011)
        for i in range(nx+1):
            x=g.left()+i*cell;line(x,g.top(),x,g.bottom())
        for j in range(ny+1):
            y=g.top()+j*cell;line(g.left(),y,g.right(),y)
        pen(MUTED,.0015);painter.drawRect(g)
        for i in range(nx):
            x=g.left()+i*cell
            _text(painter,QRectF(x,g.top()-u*.025,cell,u*.022),_col_name(i),u*.020,MUTED,True,Qt.AlignmentFlag.AlignHCenter)
        for j in range(ny):
            _text(painter,QRectF(g.left()-u*.046,g.top()+j*cell,u*.034,cell),str(j+1),u*.020,MUTED,True,Qt.AlignmentFlag.AlignRight)
        pen(RING_TONE,.0022)
        for k in (1.,.72,.44):
            rad=r*k
            painter.drawEllipse(QRectF(cx-rad,cy-rad,rad*2,rad*2))
        pen(ACCENT,.0028)
        cross=min(u*.05,r*.33)
        line(cx-cross,cy,cx+cross,cy);line(cx,cy-cross,cx,cy+cross)
        dot=max(.7,u*.002)
        painter.setBrush(QColor(ACCENT));painter.drawEllipse(QPointF(cx,cy),dot,dot)
        arm=u*.030
        for x,dx in ((frame.left(),1),(frame.right(),-1)):
            for y,dy in ((frame.top(),1),(frame.bottom(),-1)):
                line(x,y,x+dx*arm,y);line(x,y,x,y+dy*arm)
        pen(GRID_TONE,.0012)
        left=frame.left()+u*.024;right=frame.right()-u*.024
        top=frame.top()+header_h-u*.010
        bottom=frame.bottom()-footer_h+u*.010
        line(left,top,right,top);line(left,bottom,right,bottom)
        pad=u*.019
        blocks=2 if stack else 4
        bw=(right-left-(blocks-1)*pad)/blocks
        ramps=(('R  /  ROUGE','#ff0000'),('V  /  VERT','#00ff00'),
               ('B  /  BLEU','#0000ff'),('GRIS  /  NOIR → BLANC','#ffffff'))
        for i,(tag,end) in enumerate(ramps):
            x=left+(i%blocks)*(bw+pad)
            y=bottom+u*.016+(i//blocks)*u*.064
            _text(painter,QRectF(x,y,bw,u*.023),tag,u*.015,MUTED,True)
            bar=QRectF(x,y+u*.026,bw,u*.020)
            grad=QLinearGradient(bar.left(),0,bar.right(),0)
            grad.setColorAt(0,Qt.GlobalColor.black);grad.setColorAt(1,QColor(end))
            painter.fillRect(bar,grad);pen(MUTED,.001)
            painter.setBrush(Qt.BrushStyle.NoBrush);painter.drawRect(bar)
        _text(painter,QRectF(left,frame.bottom()-u*.041,right-left,u*.025),
              'WARPIFLETTE — GrG',u*.017,MUTED,True,Qt.AlignmentFlag.AlignRight)
    finally:
        painter.end()
    return im


def _identification(w,h,title,canvas,dims,clock):
    if QGuiApplication.instance() is None:
        raise RuntimeError('La mire d’identification requiert une application graphique Qt.')
    ensure_pattern_fonts()
    im=QImage(_identification_base(w,h))
    u,stack,frame,header_h,*_=_layout(w,h)
    p=QPainter(im)
    try:
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing,True)
        x=frame.left()+u*.024;y=frame.top()+u*.010
        full=frame.width()-u*.048
        left=full if stack else full*.65
        right=full-left-u*.020
        _text(p,QRectF(x,y,left,u*.028),'MIRE DE CONTRÔLE  /  IDENTIFICATION',u*.019,ACCENT,True)
        _text(p,QRectF(x,y+u*.031,left,u*.053),title or 'Test projection',u*.044,TEXT,True)
        cw,ch=canvas;g=gcd(cw,ch)
        ratio=f'{cw//g}:{ch//g}'
        size=f'CANEVAS  {cw} × {ch} px  ·  {ratio}'
        out=f'SORTIE  {dims[0]} × {dims[1]} px'
        if dims==canvas:
            _text(p,QRectF(x,y+u*.090,left,u*.026),size,u*.021,MUTED,True)
        elif stack:
            _text(p,QRectF(x,y+u*.086,left,u*.023),size,u*.019,MUTED,True)
            _text(p,QRectF(x,y+u*.112,left,u*.021),out,u*.016,MUTED)
        else:
            _text(p,QRectF(x,y+u*.090,left,u*.026),size+'  /  '+out,u*.019,MUTED,True)
        if stack:
            _text(p,QRectF(x,y+u*.132,left,u*.023),clock,u*.022,ACCENT,True,Qt.AlignmentFlag.AlignRight)
        else:
            tx=x+left+u*.020
            _text(p,QRectF(tx,y+u*.037,right,u*.022),'HEURE LOCALE',u*.017,MUTED,True,Qt.AlignmentFlag.AlignRight)
            _text(p,QRectF(tx,y+u*.061,right,u*.036),clock,u*.024,TEXT,True,Qt.AlignmentFlag.AlignRight)
    finally:
        p.end()
    return im
