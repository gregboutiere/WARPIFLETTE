"""Editor-only viewport, in canvas pixels and Qt device-independent coordinates."""
import math
from PySide6.QtCore import QPointF,QRectF

class CanvasView:
    MIN=.05
    MAX=16.
    def __init__(self):
        self.fit='canvas'
        self.zoom=1.
        self.center=None

    def layout(self,width,height,dpr,canvas,bounds=None):
        target=bounds if self.fit=='objects' and bounds is not None else canvas
        if self.fit:
            # Keep space for handles, labels and some visible outside area.
            available=(max(1,width-max(width*.14,52)),max(1,height-max(height*.14,52)))
            scale=min(available[0]/target.width(),available[1]/target.height())
            zoom=self.clamp(scale*dpr)
            center=target.center()
        else:
            zoom=self.zoom
            center=self.center if self.center is not None else canvas.center()
        scale=zoom/dpr
        return QRectF(width*.5-center.x()*scale,height*.5-center.y()*scale,
                      canvas.width()*scale,canvas.height()*scale),zoom

    @classmethod
    def clamp(cls,zoom):
        return max(cls.MIN,min(cls.MAX,zoom))

    def wheel(self,steps,anchor,area,zoom,width,height,dpr):
        new=self.clamp(zoom*1.2**max(-60,min(60,steps)))
        if new==zoom:return
        src_scale=zoom/dpr
        dst_scale=new/dpr
        world=(anchor-area.topLeft())/src_scale
        self.fit=None
        self.zoom=new
        self.center=world+(QPointF(width*.5,height*.5)-anchor)/dst_scale

    def pan(self,delta,from_center,zoom,dpr):
        self.fit=None
        self.zoom=zoom
        self.center=from_center-delta/(zoom/dpr)

    @staticmethod
    def bounds(project,mesh_transform):
        w,h=project.width,project.height
        points=[QPointF(),QPointF(w,h)]
        points.extend(QPointF(x*w,y*h) for x,y in project.quad)
        # Include the mesh control points even when another editing tool is selected.
        off=QPointF(*project.mesh_offset)
        for x,y in project.mesh_points:
            q=mesh_transform.map(QPointF(x,y))+off
            if math.isfinite(q.x()) and math.isfinite(q.y()):
                points.append(QPointF(q.x()*w,q.y()*h))
        for mask in project.masks:
            points.extend(QPointF(x*w,y*h) for x,y in mask['points'])
        x0=min(p.x() for p in points);y0=min(p.y() for p in points)
        return QRectF(x0,y0,max(p.x() for p in points)-x0,max(p.y() for p in points)-y0)
