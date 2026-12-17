"""Responsive transport strip and monochrome vector pictograms."""
from PySide6.QtCore import QByteArray,QPoint,Qt,QSize,QRectF
from PySide6.QtGui import QIconEngine,QIcon,QPainter,QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QFrame,QWidget,QHBoxLayout,QGridLayout,QSizePolicy,QPushButton,QLabel,QLayout

GLYPHS={
 'magnet':'<path d="M5 4h4v8a3 3 0 0 0 6 0V4h4v8a7 7 0 0 1-14 0zM5 8h4m6 0h4"/>',
 'camera':'<path d="M3 8h4l2-3h6l2 3h4v11H3z"/><circle cx="12" cy="13" r="3"/>',
 'play':'<path fill="currentColor" d="M8 5a.7.7 0 0 1 1-.6l11 6.9a.8.8 0 0 1 0 1.4l-11 6.9a.7.7 0 0 1-1-.6Z"/>',
 'pause':'<rect fill="currentColor" x="7" y="5" width="3" height="14" rx=".7"/><rect fill="currentColor" x="14" y="5" width="3" height="14" rx=".7"/>',
 'prev':'<path d="M5 5v14"/><path fill="currentColor" d="M18 5.3 8.5 12l9.5 6.7z"/>',
 'next':'<path d="M19 5v14"/><path fill="currentColor" d="M6 5.3l9.5 6.7L6 18.7z"/>',
 'sound':'<path d="M4 9h4l4-4v14l-4-4H4zM15.5 9.5a3.5 3.5 0 0 1 0 5m2.8-7.8a7.5 7.5 0 0 1 0 10.6"/>',
 'mute':'<path d="M4 9h4l4-4v14l-4-4H4zM16 9l5 6m0-6-5 6"/>',
 'loop':'<path d="m16 3 4 4-4 4M20 7H8a4 4 0 0 0-4 4m4 10-4-4 4-4m-4 4h12a4 4 0 0 0 4-4"/>',
 'range':'<path d="m16 3 4 4-4 4M20 7H8a4 4 0 0 0-4 4m4 10-4-4 4-4m-4 4h12a4 4 0 0 0 4-4M10 10v4m4-4v4"/>',
 'in':'<path d="M9 5H5v14h4m2-7h9m-4-4 4 4-4 4"/>',
 'out':'<path d="M15 5h4v14h-4M4 12h9m-4-4 4 4-4 4"/>',
 'all':'<path d="M8 5H4v14h4m8-14h4v14h-4M8 12h8"/>',
}

class VectorGlyph(QIconEngine):
    def __init__(self,name):
        super().__init__()
        self.name=name
        self.renderers={}
    def clone(self):
        return VectorGlyph(self.name)
    def paint(self,p,box,mode,state):
        disabled=mode==QIcon.Mode.Disabled
        r=self.renderers.get(disabled)
        if r is None:
            c='#77757e' if disabled else '#f7ede7'
            svg=(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
                 f'<g fill="none" stroke="{c}" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">'
                 f'{GLYPHS[self.name].replace("currentColor",c)}</g></svg>')
            r=QSvgRenderer(QByteArray(svg.encode('utf8')))
            self.renderers[disabled]=r
        r.render(p,QRectF(box))
    def pixmap(self,size,mode,state):
        pm=QPixmap(size);pm.fill(Qt.GlobalColor.transparent)
        p=QPainter(pm)
        try:self.paint(p,pm.rect(),mode,state)
        finally:p.end()
        return pm

def set_glyph(button,name,title,hint=''):
    if button.property('glyph')!=name:
        button.setIcon(QIcon(VectorGlyph(name)));button.setProperty('glyph',name)
    button.setAccessibleName(title)
    button.setToolTip(title+('  ·  '+hint if hint else ''))

def icon_button(name,title,fn,hint='',checkable=False):
    b=QPushButton()
    b.setObjectName('transportButton')
    b.setFixedSize(34,34);b.setIconSize(QSize(20,20));b.setCheckable(checkable)
    b.setFocusPolicy(Qt.FocusPolicy.TabFocus)
    b.clicked.connect(lambda _:fn())
    set_glyph(b,name,title,hint)
    return b

def group(*widgets):
    w=QWidget();row=QHBoxLayout(w)
    row.setContentsMargins(0,0,0,0);row.setSpacing(5)
    for child in widgets:row.addWidget(child)
    return w

STRIP_STYLE="""
QFrame#transportStrip {background:#191a22;border:1px solid #343443;border-radius:9px}
QFrame#transportStrip QWidget {background:transparent}
QFrame#transportStrip QPushButton#transportButton {background:#262733;border:1px solid #454653;border-radius:6px;padding:0}
QFrame#transportStrip QPushButton#transportButton:hover {background:#30303e;border-color:#c58761}
QFrame#transportStrip QPushButton#transportButton:checked {background:#4b3027;border:2px solid #ffa461}
QFrame#transportStrip QPushButton#transportButton:focus {border:1px solid #ffc9a6}
QFrame#transportStrip QPushButton#transportButton:checked:focus {border:2px solid #ffc9a6}
QFrame#transportStrip QLineEdit#transportTimecode {background:#0e1016;color:#ffefe2;border:1px solid #393a48;border-radius:5px;font-family:Consolas,monospace;font-size:15px;font-weight:600;padding:2px 6px}
QFrame#transportStrip QLineEdit#transportTimecode:focus {border-color:#ffa461}
QFrame#transportStrip QLabel#transportFps {color:#bcbac8;font-size:11px}
QFrame#transportStrip QLabel#transportDuration {color:#ddd5d1;font-family:Consolas,monospace;font-size:12px}
"""

class TransportStrip(QFrame):
    def __init__(self,left,marks,audio,readout,timeline,lengths,parent=None):
        super().__init__(parent)
        self.setObjectName('transportStrip');self.setStyleSheet(STRIP_STYLE)
        self.grid=QGridLayout(self);self.grid.setContentsMargins(10,8,10,8)
        self.grid.setHorizontalSpacing(12);self.grid.setVerticalSpacing(4)
        self.parts=(left,marks,audio,readout,timeline,lengths)
        for part in self.parts:part.setParent(self)
        self.wide=None;self.reflow(1000)
    def reflow(self,width):
        left,marks,audio,readout,timeline,lengths=self.parts
        required=readout.sizeHint().width()+lengths.sizeHint().width()+3*12+460
        wide=width>=required
        if self.wide==wide:return
        self.wide=wide
        for part in self.parts:self.grid.removeWidget(part)
        for c in range(5):self.grid.setColumnStretch(c,0)
        if wide:
            self.grid.addWidget(left,0,0,Qt.AlignmentFlag.AlignLeft)
            self.grid.addWidget(marks,0,1,Qt.AlignmentFlag.AlignLeft)
            self.grid.addWidget(audio,0,3,1,2,Qt.AlignmentFlag.AlignRight)
            self.grid.addWidget(readout,1,0,1,2,Qt.AlignmentFlag.AlignLeft)
            self.grid.addWidget(timeline,1,2,1,2)
            self.grid.addWidget(lengths,1,4,Qt.AlignmentFlag.AlignRight)
            self.grid.setColumnStretch(2,1)
        else:
            self.grid.addWidget(left,0,0,Qt.AlignmentFlag.AlignLeft)
            self.grid.addWidget(marks,0,1,Qt.AlignmentFlag.AlignLeft)
            self.grid.addWidget(audio,0,2,Qt.AlignmentFlag.AlignRight)
            self.grid.addWidget(timeline,1,0,1,3)
            self.grid.addWidget(readout,2,0,1,2,Qt.AlignmentFlag.AlignLeft)
            self.grid.addWidget(lengths,2,2,Qt.AlignmentFlag.AlignRight)
            self.grid.setColumnStretch(2,1)
    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.reflow(event.size().width())

class WrapCommands(QWidget):
    """Keep the other existing toolbars from imposing a wide window."""
    def __init__(self,parent=None):
        super().__init__(parent)
        self.items=[];self.last=None;self.stretch_at=None
        self.box=QGridLayout(self)
        self.box.setContentsMargins(0,0,0,0)
        self.box.setSpacing(6)
        self.box.setSizeConstraint(QLayout.SizeConstraint.SetNoConstraint)
    def addWidget(self,w):
        w.setParent(self);self.items.append(w);self.last=None
        self.reflow()
    def addStretch(self,amount=1):
        self.stretch_at=len(self.items);self.last=None;self.reflow()
    def sizeHint(self):
        return QSize(sum(w.sizeHint().width()+6 for w in self.items),self.minimumHeight())
    def minimumSizeHint(self):
        return QSize(max((w.minimumSizeHint().width() for w in self.items),default=0),self.minimumHeight())
    def reflow(self):
        if not self.items:return
        rows=[[]];used=0
        for i,w in enumerate(self.items):
            required=max(w.minimumSizeHint().width(),w.sizeHint().width())
            if rows[-1] and used+required>self.width():
                rows.append([]);used=0
            rows[-1].append(i);used+=required+6
        key=tuple(tuple(row) for row in rows)
        if self.last==key:return
        self.last=key
        while self.box.count():
            item=self.box.takeAt(0)
            if item.layout():
                row=item.layout()
                while row.count():row.takeAt(0)
                row.deleteLater()
        n=len(self.items)
        for i in range(n+1):self.box.setColumnStretch(i,0)
        if len(rows)==1 and self.stretch_at==1:
            self.box.setColumnStretch(1,1)
            for i,w in enumerate(self.items):self.box.addWidget(w,0,i+int(i>=1),Qt.AlignmentFlag.AlignLeft)
        else:
            self.box.setColumnStretch(n,1)
            # Each physical row owns its horizontal layout; unrelated buttons do not widen columns.
            for j,row in enumerate(rows):
                line=QHBoxLayout();line.setSpacing(6)
                for i in row:line.addWidget(self.items[i])
                line.addStretch(1);self.box.addLayout(line,j,0,1,n)
        ht=sum(max(self.items[i].sizeHint().height() for i in row) for row in rows)+6*(len(rows)-1)
        self.setMinimumHeight(ht);self.updateGeometry()
    def resizeEvent(self,e):
        super().resizeEvent(e);self.reflow()
