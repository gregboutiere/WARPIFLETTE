
"""Continuous inverse mesh, soft masks, and one raster path for output and preview."""
from pathlib import Path
import sys
import math
from functools import lru_cache
import numpy as np
vendor=Path(__file__).with_name('.deps')
if vendor.is_dir():sys.path.insert(0,str(vendor))
import cv2 as cv
from PySide6.QtGui import QImage
cv.setNumThreads(3)

DENSITIES=(2,3,5,9)
FILTERS={'Bilinéaire':cv.INTER_LINEAR,'Bicubique':cv.INTER_CUBIC,'Lanczos':cv.INTER_LANCZOS4}
N=193
LO,SPAN=-.75,2.5
S=385

def identity(n):
    return [[x/(n-1),y/(n-1)] for y in range(n) for x in range(n)]

def valid_polygon(points):
    try:
        if not 3<=len(points)<=64 or any(len(p)!=2 or not all(math.isfinite(x) and abs(x)<=4 for x in p) for p in points):return False
        p=np.asarray(points,dtype=np.float64)
        if abs(cv.contourArea(p.astype(np.float32)))<1e-5:return False
        def cross(a,b):return a[0]*b[1]-a[1]*b[0]
        n=len(p)
        for i in range(n):
            a,b=p[i],p[(i+1)%n]
            if np.linalg.norm(b-a)<1e-5:return False
            for j in range(i+2,n):
                if i==0 and j==n-1:continue
                c,d=p[j],p[(j+1)%n]
                if max(min(a[0],b[0]),min(c[0],d[0]))>min(max(a[0],b[0]),max(c[0],d[0])):continue
                if max(min(a[1],b[1]),min(c[1],d[1]))>min(max(a[1],b[1]),max(c[1],d[1])):continue
                if cross(b-a,c-a)*cross(b-a,d-a)<=1e-12 and cross(d-c,a-c)*cross(d-c,b-c)<=1e-12:return False
        return True
    except (TypeError,ValueError):return False

def mesh_field(n,points,steps=N):
    if n not in DENSITIES or len(points)!=n*n:raise ValueError('Maillage incomplet.')
    controls=np.asarray(points,dtype=np.float32).reshape(n,n,2)
    if not np.isfinite(controls).all() or (controls<-.5).any() or (controls>1.5).any():
        raise ValueError('Point de maillage hors limites.')
    d=controls-np.asarray(identity(n),dtype=np.float32).reshape(n,n,2)
    x,y=np.meshgrid(np.linspace(0,n-1,steps,dtype=np.float32),np.linspace(0,n-1,steps,dtype=np.float32))
    # True Catmull–Rom (OpenCV remap quantizes coordinates, which is not appropriate here).
    def coefficients(a):
        base=np.floor(a).astype(np.int32); f=a-base; f2=f*f; f3=f*f2
        w=(-.5*f+f2-.5*f3,1-2.5*f2+1.5*f3,.5*f+2*f2-1.5*f3,-.5*f2+.5*f3)
        return [(np.clip(base+i-1,0,n-1),q.astype(np.float32)) for i,q in enumerate(w)]
    out=np.zeros((steps,steps,2),np.float32)
    for (ix,ax) in coefficients(x):
        for (iy,ay) in coefficients(y):out+=d[iy,ix]*(ax*ay)[:,:,None]
    return out

def validate_mesh(n,points):
    field=mesh_field(n,points,65)
    a,b=np.gradient(field[:,:,0],1/64); c,d=np.gradient(field[:,:,1],1/64)
    if np.min((1+b)*(1+c)-a*d)<.12:raise ValueError('Maillage replié : rapproche ce point de sa position précédente.')
    q=np.linspace(0,1,65)
    # Check the deformed perimeter as well as local orientation.
    i=np.arange(0,65,4)
    edges=np.concatenate([field[0,i]+np.stack([q[i],np.zeros(len(i))],axis=1),
      field[i[1:],-1]+np.stack([np.ones(len(i)-1),q[i[1:]]],axis=1),
      field[-1,i[-2::-1]]+np.stack([q[i[-2::-1]],np.ones(len(i)-1)],axis=1),
      field[i[-2:0:-1],0]+np.stack([np.zeros(len(i)-2),q[i[-2:0:-1]]],axis=1)])
    if not valid_polygon(edges.tolist()):raise ValueError('Le contour du maillage se croise.')

def pinv_mesh(n,points,steps=S,field_steps=N):
    field=mesh_field(n,points,field_steps)
    sx,sy=np.meshgrid(np.linspace(LO,LO+SPAN,steps,dtype=np.float32),np.linspace(LO,LO+SPAN,steps,dtype=np.float32))
    u,v=sx.copy(),sy.copy()
    a,b=np.gradient(field[:,:,0],1/(field_steps-1)); c,d=np.gradient(field[:,:,1],1/(field_steps-1))
    arr=np.ascontiguousarray(np.dstack((b,a,d,c)),dtype=np.float32)
    def lookup(frame,x,y):return cv.remap(frame,x*(field_steps-1),y*(field_steps-1),cv.INTER_LINEAR,borderMode=cv.BORDER_REPLICATE)
    for _ in range(13):
        disp=lookup(field,u,v); der=lookup(arr,u,v)
        rx=u+disp[:,:,0]-sx; ry=v+disp[:,:,1]-sy
        aa=1+der[:,:,0]*((u>=0)&(u<=1)); bb=der[:,:,1]*((v>=0)&(v<=1))
        cc=der[:,:,2]*((u>=0)&(u<=1)); dd=1+der[:,:,3]*((v>=0)&(v<=1))
        det=aa*dd-bb*cc;det=np.where(np.abs(det)<.08,.08,det)
        u-=np.clip((dd*rx-bb*ry)/det,-.2,.2)
        v-=np.clip((aa*ry-cc*rx)/det,-.2,.2)
    return np.ascontiguousarray(np.dstack((u,v)),dtype=np.float32)

@lru_cache(maxsize=6)
def preview_inverse(n,points,interactive=False):
    if not interactive:return pinv_mesh(n,points)
    steps=129 if n>=9 else 97
    return pinv_mesh(n,points,steps,steps)

def mask_alpha(masks,w,h,logical_w,aa=1):
    if not masks:return None
    alpha=np.ones((h,w),np.float32)
    for m in masks:
        if not m.get('enabled',True):continue
        contour=np.round(np.array(m['points'])*[w,h]*16).astype(np.int32)
        inside=np.zeros((h,w),np.uint8);cv.fillPoly(inside,[contour],1,shift=4)
        width=m['feather']*w/logical_w
        if width>.75:
            sd=cv.distanceTransform(inside,cv.DIST_L2,3)-cv.distanceTransform(1-inside,cv.DIST_L2,3)
            cut=np.clip(.5+sd/max(1,width),0,1)
            cut=cut*cut*(3-2*cut)
        elif aa>1:
            edge=np.zeros((h,w),np.uint8)
            cv.fillPoly(edge,[contour],255,lineType=cv.LINE_AA,shift=4)
            cut=edge.astype(np.float32)/255
        else:cut=inside.astype(np.float32)
        if m.get('invert',False):alpha*=cut
        else:alpha*=1-cut
    return np.round(alpha*255).astype(np.uint8)

class Raster:
    def __init__(self,project,rect,w,h,sw,sh,filter_name,ss=1,aa=1,preview=False,interactive=False):
        self.target=(w,h);self.ss=ss
        w,h=max(2,round(w*ss)),max(2,round(h*ss))
        if w*h>34_000_000:raise ValueError('Supersampling trop lourd à cette résolution. Réduis le facteur.')
        self.size=(w,h);self.filter=FILTERS[filter_name]
        H=cv.getPerspectiveTransform(np.float32([[0,0],[1,0],[1,1],[0,1]]),np.float32(project.quad))
        H=np.linalg.inv(H)
        inv=None
        if project.mesh_on:
            inv=(preview_inverse(project.mesh_n,tuple(map(tuple,project.mesh_points)),interactive) if preview
                 else pinv_mesh(project.mesh_n,project.mesh_points))
        self.xy=np.empty((h,w,2),dtype=np.float32)
        self.valid=np.empty((h,w),dtype=np.uint8)
        x=(np.arange(w,dtype=np.float32)[None,:]+.5)/w
        for first in range(0,h,128):
            y=(np.arange(first,min(h,first+128),dtype=np.float32)[:,None]+.5)/h
            gx,gy=(x-project.mesh_offset[0],y-project.mesh_offset[1]) if project.mesh_on else (x,y)
            den=H[2,0]*gx+H[2,1]*gy+H[2,2]
            den=np.where(np.abs(den)<1e-12,1e-12,den)
            u=((H[0,0]*gx+H[0,1]*gy+H[0,2])/den).astype(np.float32)
            v=((H[1,0]*gx+H[1,1]*gy+H[1,2])/den).astype(np.float32)
            if inv is not None:
                inv_factor=(inv.shape[0]-1)/SPAN
                uv=cv.remap(inv,(u-LO)*inv_factor,(v-LO)*inv_factor,cv.INTER_LINEAR,borderMode=cv.BORDER_CONSTANT,borderValue=(-2,-2))
                u,v=uv[:,:,0],uv[:,:,1]
            tx=(u*project.width-rect.x())/rect.width()
            ty=(v*project.height-rect.y())/rect.height()
            good=(u>=0)&(u<=1)&(v>=0)&(v<=1)&(tx>=0)&(tx<=1)&(ty>=0)&(ty<=1)
            end=first+u.shape[0]
            if aa>1 and u.shape[0]>1:
                # Geometric multisampling in software; sample positions stay inside the destination pixel.
                # Finite differences of the inverse map provide local sub-pixel coordinates.
                uy,ux=np.gradient(u);vy,vx=np.gradient(v)
                offsets=[(-.25,-.25),(.25,.25)] if aa==2 else (
                    [(-.25,-.25),(.25,-.25),(-.25,.25),(.25,.25)] if aa==4 else
                    [(-.375,-.125),(-.125,-.375),(.125,-.125),(.375,-.375),
                     (-.375,.375),(-.125,.125),(.125,.375),(.375,.125)])
                coverage=np.zeros_like(u,dtype=np.uint8)
                for ox,oy in offsets:
                    r=u+ox*ux+oy*uy; q=v+ox*vx+oy*vy
                    mx=(r*project.width-rect.x())/rect.width()
                    my=(q*project.height-rect.y())/rect.height()
                    coverage+=((r>=0)&(r<=1)&(q>=0)&(q<=1)&(mx>=0)&(mx<=1)&(my>=0)&(my<=1)).astype(np.uint8)
                self.valid[first:end]=np.round(coverage*(255/aa)).astype(np.uint8)
            else:self.valid[first:end]=good.astype(np.uint8)*255
            self.xy[first:end,:,0]=np.clip(tx*sw-.5,0,sw-1)
            self.xy[first:end,:,1]=np.clip(ty*sh-.5,0,sh-1)
        alpha=mask_alpha(project.masks if project.masks_on else [],w,h,project.width,aa)
        if alpha is not None:self.valid=cv.multiply(self.valid,alpha,scale=1/255)
        self.coords=cv.convertMaps(self.xy,None,cv.CV_16SC2)
        self.xy=None
        self.preview=preview
        self.rgb_coverage=cv.cvtColor(self.valid,cv.COLOR_GRAY2RGB) if preview else None

    def draw(self,img):
        im=img.convertToFormat(QImage.Format.Format_RGB888)
        rgb=np.frombuffer(im.constBits(),dtype=np.uint8).reshape((im.height(),im.bytesPerLine()))[:,:im.width()*3].reshape(im.height(),im.width(),3)
        pixels=cv.remap(rgb,*self.coords,self.filter,borderMode=cv.BORDER_REPLICATE)
        if self.preview:
            cv.multiply(pixels,self.rgb_coverage,dst=pixels,scale=1/255)
        else:
            pixels=cv.multiply(pixels,cv.cvtColor(self.valid,cv.COLOR_GRAY2RGB),scale=1/255)
        if self.size!=self.target:pixels=cv.resize(pixels,self.target,interpolation=cv.INTER_AREA)
        h,w=pixels.shape[:2]
        return QImage(pixels.data,w,h,pixels.strides[0],QImage.Format.Format_RGB888).copy()

