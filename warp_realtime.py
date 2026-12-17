"""Bounded CPU rendering away from the editor event loop."""
from PySide6.QtGui import QImage
from warp_core import Warp

class RasterLane:
    """One mutable Warp per view, exclusively used by the raster worker."""
    def __init__(self):
        self.key=None
        self.warp=None

    def render(self, key, spec, aspect, im, w, h, interactive=False):
        if self.key!=key:
            warp=Warp(spec,*aspect)
            self.warp,self.key=warp,key
        return self.warp.raster_image(im,w,h,interactive=interactive)
