"""Source-space, shared SDR corrections (RGBA8888; alpha unchanged)."""
import math
from functools import lru_cache

import cv2
import numpy as np
from PySide6.QtGui import QImage

DEFAULT_COLOR = dict.fromkeys(('brightness','contrast','gamma','saturation','temperature','tint'), 0.0)

def validate_color(mapping):
    if not isinstance(mapping, dict) or set(mapping)-DEFAULT_COLOR.keys():
        raise ValueError('Correction colorimétrique invalide.')
    result = DEFAULT_COLOR.copy()
    for key, value in mapping.items():
        if type(value) not in (int,float) or not math.isfinite(value) or not -100 <= value <= 100:
            raise ValueError('Les corrections colorimétriques vont de −100 à +100.')
        result[key] = float(value)
    return result

@lru_cache(maxsize=32)
def _parameters(brightness, contrast, gamma, saturation, temperature, tint):
    contrast = 2 ** (contrast / 100)
    exponent = 2 ** (-gamma / 100)
    saturation = 1 + saturation / 100
    temperature /= 100
    tint /= 100
    # Relative RGB gains: higher temperature = warmer, higher tint = more magenta.
    gain = np.array([1+.20*temperature+.10*tint, 1-.18*tint, 1-.20*temperature+.10*tint])
    rgb = saturation*np.eye(3) + (1-saturation)*np.tile([.2126,.7152,.0722], (3,1))
    matrix = np.eye(4, dtype=np.float32)
    matrix[:3,:3] = gain[:,None]*rgb
    ramp = np.arange(256,dtype=np.float64) / 255
    ramp = np.clip((ramp-.5)*contrast+.5+brightness/200,0,1)**exponent
    lut = np.empty((1,256,4),dtype=np.uint8)
    lut[0,:,:3] = np.rint(ramp*255).astype(np.uint8)[:,None]
    lut[0,:,3] = np.arange(256,dtype=np.uint8)
    return matrix,lut

def apply_color(image, mapping):
    if image.isNull() or not mapping or not any(mapping.values()):
        return image
    params = validate_color(mapping)
    matrix,lut = _parameters(*params.values())
    rgba = image.convertToFormat(QImage.Format.Format_RGBA8888)
    bits = np.ndarray((rgba.height(),rgba.width(),4),np.uint8,buffer=rgba.constBits(),
                      strides=(rgba.bytesPerLine(),4,1))
    result = QImage(rgba.size(),QImage.Format.Format_RGBA8888)
    if result.isNull():
        raise MemoryError('Impossible d’allouer le rendu colorimétrique.')
    out = np.ndarray(bits.shape,np.uint8,buffer=result.bits(),strides=(result.bytesPerLine(),4,1))
    if any(params[k] for k in ('saturation','temperature','tint')):
        cv2.transform(bits,matrix,dst=out)
        if any(params[k] for k in ('brightness','contrast','gamma')):
            cv2.LUT(out,lut,dst=out)
    else:
        cv2.LUT(bits,lut,dst=out)
    return result
