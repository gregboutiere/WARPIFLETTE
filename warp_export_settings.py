
"""Pure export settings for WARPIFLETTE. Canvas and export geometry are independent."""
from dataclasses import dataclass, replace
from math import isfinite

SIZES={
 'HD':(1280,720),'Full HD':(1920,1080),'WUXGA':(1920,1200),
 'QHD':(2560,1440),'UHD':(3840,2160),'DCI 4K':(4096,2160)
}
SOURCES=(*SIZES,'canvas','projector','custom')
CUSTOM='Personnalisé'
SAFE_HD='BrightSign Full HD Safe'
SAFE_UHD='BrightSign UHD Safe'
PROFILES={'h264':('High','Main','Baseline'),'h265':('Main',)}
RATES=('CBR','VBR plafonné','CRF')
AUDIO_SAMPLING=(44100,48000)

@dataclass(frozen=True)
class ExportSelection:
    name:str=CUSTOM
    resolution:str='canvas'
    width:int=1920
    height:int=1080
    profile:str='High'
    audio_codec:str='AAC-LC'
    sample_rate:int=48000
    channels:int=2

def pixels(w,h):
    if any(type(n) is not int or n<32 or n>8192 or n%2 for n in (w,h)):
        raise ValueError('MP4 4:2:0 : largeur et hauteur paires, de 32 à 8192 px.')
    return w,h

def output_size(selection,canvas,projector=None):
    if selection.resolution=='canvas':return pixels(*canvas)
    if selection.resolution=='projector':
        if projector is None:raise ValueError('Sélectionne un projecteur connecté.')
        return pixels(*projector)
    if selection.resolution=='custom':return pixels(selection.width,selection.height)
    return pixels(*SIZES[selection.resolution])

def centered_viewport(canvas,output):
    cw,ch=canvas
    if cw<=0 or ch<=0:raise ValueError('Canevas invalide.')
    ow,oh=pixels(*output)
    # Fit by a single scalar: never independently stretch X and Y.
    s=min(ow/cw,oh/ch)
    w,h=cw*s,ch*s
    return (ow-w)/2,(oh-h)/2,w,h

def preset(name):
    if name not in (SAFE_HD,SAFE_UHD):raise ValueError('Preset inconnu.')
    uhd=name==SAFE_UHD
    size='UHD' if uhd else 'Full HD'
    w,h=SIZES[size]
    return (ExportSelection(name,size,w,h,'Main' if uhd else 'High','AAC-LC',48000,2),{
        'profile':'h265' if uhd else 'h264','output_fps':'','bitrate_mode':'CBR',
        'bitrate':20.0,'crf':18,'encoder':'Auto','level':'','audio_bitrate':256,
        'audio_copy':False,'direct_copy':True,'export_filter':'Bilinéaire',
        'export_aa':1,'supersample':1.0,
    })

def change(selection,**edited):
    result=replace(selection,**edited)
    return result if result==selection else replace(result,name=CUSTOM)

