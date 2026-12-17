"""Video timeline with separate mouse handles for In and Out."""
from PySide6.QtCore import Qt,Signal,QPointF,QRectF
from PySide6.QtGui import QPainter,QColor,QPolygonF,QPen
from PySide6.QtWidgets import QWidget

class VideoTimeline(QWidget):
    seek=Signal(int)
    selection=Signal(int,int)

    def __init__(self,parent=None):
        super().__init__(parent)
        self.total=0;self.first=0;self.last=0;self.head=0;self.drag=None
        self.setMinimumSize(120,35)
        self.setToolTip('Clique pour déplacer la tête de lecture. Tire les poignées In / Out pour modifier la sélection.')

    def reset(self,n,first=0,last=None):
        self.total=max(0,n)
        self.first=max(0,min(first,self.total-1))
        self.last=0 if not n else max(self.first+1,min(n,n if last is None else last))
        self.head=0;self.update()

    def set_head(self,n):
        n=max(0,min(n,max(0,self.total-1)))
        if self.head!=n:self.head=n;self.update()

    def set_selection(self,a,b):
        if not self.total:return
        a=max(0,min(a,self.total-1));b=max(a+1,min(b,self.total))
        if (a,b)!=(self.first,self.last):
            self.first,self.last=a,b;self.update();self.selection.emit(a,b)

    def x(self,number):
        return 12+max(1,self.width()-24)*number/max(1,self.total)

    def number(self,x):
        return max(0,min(self.total,round((x-12)*self.total/max(1,self.width()-24))))

    def paintEvent(self,e):
        p=QPainter(self)
        try:
            p.setRenderHint(QPainter.RenderHint.Antialiasing,True)
            y=self.height()*.5
            p.fillRect(QRectF(self.x(0),y-3,self.x(self.total)-self.x(0),6),QColor('#413e4a'))
            if not self.total:return
            p.fillRect(QRectF(self.x(self.first),y-3,max(1,self.x(self.last)-self.x(self.first)),6),QColor('#9e5137'))
            for n,sign in ((self.first,-1),(self.last,1)):
                x=self.x(n);p.setPen(Qt.PenStyle.NoPen);p.setBrush(QColor('#ffa461'))
                p.drawPolygon(QPolygonF([QPointF(x,y+5*sign),QPointF(x-5,y+12*sign),QPointF(x+5,y+12*sign)]))
            x=self.x(self.head)
            p.setPen(QPen(QColor('#ffe9da'),2))
            p.drawLine(QPointF(x,y-5),QPointF(x,y+5))
        finally:p.end()

    def mousePressEvent(self,e):
        if not self.total or e.button()!=Qt.MouseButton.LeftButton:return
        pt=e.position();y=self.height()*.5
        a,b=abs(pt.x()-self.x(self.first)),abs(pt.x()-self.x(self.last))
        self.drag='in' if pt.y()<y-3 and a<=11 else 'out' if pt.y()>y+3 and b<=11 else 'head'
        self.press_number=self.number(pt.x())
        if self.drag=='head':self.move_pointer(pt)
        e.accept()

    def mouseMoveEvent(self,e):
        if self.drag:self.move_pointer(e.position());e.accept()

    def mouseReleaseEvent(self,e):
        if self.drag and e.button()==Qt.MouseButton.LeftButton:
            if self.drag=='head' or self.number(e.position().x())!=self.press_number:self.move_pointer(e.position())
            self.drag=None;e.accept()

    def move_pointer(self,pt):
        n=self.number(pt.x())
        if self.drag=='in':self.set_selection(min(n,self.last-1),self.last)
        elif self.drag=='out':self.set_selection(self.first,max(n,self.first+1))
        else:
            self.set_head(n);self.seek.emit(self.head)
