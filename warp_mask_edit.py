
"""Pure geometry and picking for the WARPIFLETTE mask editor."""
from math import atan2, cos, sin, hypot
from copy import deepcopy

def inside(poly,p):
    x,y=p
    count=False
    for i,(ax,ay) in enumerate(poly):
        bx,by=poly[(i+1)%len(poly)]
        if (ay>y)!=(by>y) and x<ax+(y-ay)*(bx-ax)/(by-ay):
            count=not count
    return count

def distance_to_edge(poly,p):
    best=float('inf')
    for i,(ax,ay) in enumerate(poly):
        bx,by=poly[(i+1)%len(poly)]
        dx,dy=bx-ax,by-ay
        if dx==dy==0:continue
        t=max(0,min(1,((p[0]-ax)*dx+(p[1]-ay)*dy)/(dx*dx+dy*dy)))
        best=min(best,hypot(p[0]-ax-t*dx,p[1]-ay-t*dy))
    return best

def bounds(poly):
    xs,ys=zip(*poly)
    return min(xs),min(ys),max(xs),max(ys)

def handles(poly):
    x0,y0,x1,y1=bounds(poly)
    return {'scale':(x1+15,y1+15),'rotate':((x0+x1)*.5,y0-27)}

def hit(polygons,active,p):
    # Handles belong only to the selection; inactive masks can always be picked by their fill.
    if active is not None and 0<=active<len(polygons):
        poly=polygons[active]
        distances=[hypot(x-p[0],y-p[1]) for x,y in poly]
        if distances and min(distances)<=9:
            return active,'vertex',distances.index(min(distances))
        for mode,(x,y) in handles(poly).items():
            if hypot(x-p[0],y-p[1])<=10:return active,mode,None
    for i in reversed(range(len(polygons))):
        poly=polygons[i]
        distances=[hypot(x-p[0],y-p[1]) for x,y in poly]
        if distances and min(distances)<=8:return i,'vertex',distances.index(min(distances))
        if inside(poly,p) or distance_to_edge(poly,p)<=5:return i,'move',None
    return None

def transform(poly,kind,start,end,index=None):
    """Points and cursor are screen pixels to preserve rotations on nonsquare canvases."""
    dx,dy=end[0]-start[0],end[1]-start[1]
    if kind=='move':return [[x+dx,y+dy] for x,y in poly]
    if kind=='vertex':
        q=deepcopy(poly);q[index]=[q[index][0]+dx,q[index][1]+dy];return q
    l,t,r,b=bounds(poly); cx=(l+r)/2;cy=(t+b)/2
    sx,sy=start[0]-cx,start[1]-cy;ex,ey=end[0]-cx,end[1]-cy
    if kind=='rotate':
        a=atan2(ey,ex)-atan2(sy,sx); c,s=cos(a),sin(a)
        return [[cx+c*(x-cx)-s*(y-cy),cy+s*(x-cx)+c*(y-cy)] for x,y in poly]
    if kind=='scale':
        f=max(.04,min(16,hypot(ex,ey)/max(.01,hypot(sx,sy))))
        return [[cx+(x-cx)*f,cy+(y-cy)*f] for x,y in poly]
    raise ValueError('Geste de masque inconnu.')

