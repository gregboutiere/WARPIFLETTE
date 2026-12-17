
"""Shared projective renderer and offline export. No capture and no source writes."""
from dataclasses import dataclass, asdict, field
from fractions import Fraction
from collections import deque
from dataclasses import replace
from pathlib import Path
import json, math, os, shutil, subprocess as sp, tempfile, time
from warp_encoder import Hardware, hardware_candidates, hardware_args, hardware_input, encode_filter
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QImage, QPainter, QPolygonF, QTransform

from warp_geometry import DENSITIES, FILTERS, Raster, identity, validate_mesh, valid_polygon
from warp_v1_color import DEFAULT_COLOR,validate_color,apply_color
from warp_export_settings import ExportSelection,SOURCES,PROFILES,AUDIO_SAMPLING,output_size,centered_viewport

BASE_QUAD = [[0.,0.],[1.,0.],[1.,1.],[0.,1.]]
MODES = ('Ajuster', 'Remplir', 'Étirer', 'Taille native', 'Manuel')
FPS_CHOICES = ('24000/1001','24','25','30000/1001','30','50','60000/1001','60')
NO_WINDOW = getattr(sp, 'CREATE_NO_WINDOW', 0)

@dataclass
class Project:
    media: str = ''
    width: int = 1920
    height: int = 1080
    quad: list = field(default_factory=lambda: [p[:] for p in BASE_QUAD])
    mode: str = 'Ajuster'
    zoom: float = 1.
    x: float = 0.
    y: float = 0.
    audio: int = 0
    screen: str = ''
    profile: str = 'h264'
    version: int = 1
    # Empty keeps native CFR or a sensible nominal cadence for VFR.
    output_fps: str = ''
    mesh_on: bool = False
    mesh_offset: list = field(default_factory=lambda:[0.,0.])
    mesh_n: int = 3
    mesh_points: list = field(default_factory=lambda: identity(3))
    masks_on: bool = False
    masks: list = field(default_factory=list)
    preview_res: int = 960
    preview_filter: str = 'Bilinéaire'
    export_filter: str = 'Bilinéaire'
    supersample: float = 1.0
    preview_aa: int = 1
    export_aa: int = 1
    bitrate_mode: str = 'CRF'
    bitrate: float = 20.0
    crf: int = 18
    audio_bitrate: int = 256
    audio_copy: bool = False
    encoder: str = 'CPU'
    level: str = ''
    direct_copy: bool = True
    board: str = 'Non renseigné'
    export_pick: ExportSelection = field(default_factory=ExportSelection)
    projector_size: list = field(default_factory=list)
    in_frame: int = 0
    out_frame: int | None = None
    color: dict = field(default_factory=lambda:dict(DEFAULT_COLOR))
    point_locks: dict = field(default_factory=dict)
    flip_x: bool = False
    flip_y: bool = False

    def validate(self):
        if self.version != 1 or self.mode not in MODES or self.profile not in ('h264','h265'):
            raise ValueError('Format de projet inconnu.')
        if any(type(n) is not int or not 32 <= n <= 8192 for n in (self.width,self.height)):
            raise ValueError('Dimensions de sortie : 32 à 8192 pixels par axe.')
        if type(self.audio) is not int or self.audio < -1:
            raise ValueError('Piste audio invalide.')
        if self.output_fps not in ('',*FPS_CHOICES) or not isinstance(self.media,str) or not isinstance(self.screen,str):
            raise ValueError('Projet invalide.')
        if (type(self.in_frame) is not int or self.in_frame<0 or (self.out_frame is not None
            and (type(self.out_frame) is not int or self.out_frame<=self.in_frame))):
            raise ValueError('Sélection In/Out invalide.')
        if not all(isinstance(n,(float,int)) and math.isfinite(n) for n in (self.zoom,self.x,self.y)) or not .01<=self.zoom<=30 or max(abs(self.x),abs(self.y))>32768:
            raise ValueError('Placement invalide.')
        if not valid_quad(self.quad):
            raise ValueError('Quad croisé, retourné ou presque plat.')
        if len(self.mesh_offset)!=2 or not all(isinstance(n,(int,float)) and math.isfinite(n) and abs(n)<=4 for n in self.mesh_offset):
            raise ValueError('Déplacement du mesh invalide.')
        if self.mesh_n not in DENSITIES or len(self.mesh_points)!=self.mesh_n**2:
            raise ValueError('Maillage invalide.')
        if self.mesh_on:validate_mesh(self.mesh_n,self.mesh_points)
        if not isinstance(self.masks,list) or len(self.masks)>12:
            raise ValueError('Maximum 12 masques.')
        for m in self.masks:
            if not isinstance(m,dict) or not valid_polygon(m.get('points',[])) or not isinstance(m.get('feather'),(int,float)) or not 0<=m['feather']<=1000:
                raise ValueError('Polygone ou adoucissement invalide.')
        if self.preview_res not in (480,960,1920) or self.preview_filter not in FILTERS or self.export_filter not in FILTERS or self.supersample not in (1,1.5,2) or self.preview_aa not in (1,2,4,8) or self.export_aa not in (1,2,4,8):
            raise ValueError('Paramètres de qualité invalides.')
        if self.bitrate_mode not in ('CRF','VBR plafonné','CBR') or not isinstance(self.bitrate,(float,int)) or not 1<=self.bitrate<=150 or type(self.crf) is not int or not 0<=self.crf<=51:
            raise ValueError('Débit ou qualité vidéo invalide.')
        if self.audio_bitrate not in (128,160,192,224,256,288) or self.encoder not in ('Auto','CPU','NVENC','Hardware') or self.level not in ('','4.1','4.2','5.0','5.1','5.2','6.0'):
            raise ValueError('Paramètres d’encodage invalides.')
        q=self.export_pick
        if not isinstance(q,ExportSelection) or q.resolution not in SOURCES or q.profile not in ('High','Main','Baseline') or q.audio_codec not in ('AAC-LC','Sans son') or q.sample_rate not in AUDIO_SAMPLING or q.channels not in (1,2):
            raise ValueError('Paramètres de sortie invalides.')
        self.color=validate_color(self.color)
        from warp_v1_precision import validate_point_locks
        validate_point_locks(self)
        if type(self.flip_x) is not bool or type(self.flip_y) is not bool:raise ValueError("Retournement invalide.")
        return self

    def save(self,path):
        self.validate()
        target=Path(path); tmp=target.with_name(target.name+'.part')
        tmp.write_text(json.dumps(asdict(self),ensure_ascii=False,indent=2),encoding='utf-8')
        os.replace(tmp,target)

    @classmethod
    def load(cls,path):
        with Path(path).open(encoding='utf-8') as f: data=json.load(f)
        if 'export_pick' in data:data['export_pick']=ExportSelection(**data['export_pick'])
        elif data.get('profile')=='h265':data['export_pick']=ExportSelection(profile='Main')
        return cls(**data).validate()

def valid_quad(corners):
    try:
        if len(corners)!=4 or not all(len(p)==2 and all(math.isfinite(x) and abs(x)<=4 for x in p) for p in corners): return False
        for i in range(4):
            a,b,c=(corners[(i+j)%4] for j in range(3))
            if (b[0]-a[0])*(c[1]-b[1])-(b[1]-a[1])*(c[0]-b[0])<=1e-5: return False
        return True
    except (TypeError, ValueError): return False

class Warp:
    """One inverse-sampled homography for the editor, projector and export."""
    def __init__(self, project, source_width, source_height):
        self.p=project.validate(); self.raster=None; self.raster_key=None
        w,h=project.width,project.height
        poly=lambda points: QPolygonF([QPointF(x,y) for x,y in points])
        self.transform=QTransform()
        if not QTransform.quadToQuad(poly([(0,0),(w,0),(w,h),(0,h)]),
                   poly([(x*w,y*h) for x,y in project.quad]), self.transform):
            raise ValueError('Impossible de calculer la perspective.')
        factor=min(w/source_width,h/source_height)
        if project.mode=='Remplir': factor=max(w/source_width,h/source_height)
        elif project.mode=='Taille native': factor=1.
        elif project.mode=='Manuel': factor*=project.zoom
        dw,dh=(w,h) if project.mode=='Étirer' else (source_width*factor,source_height*factor)
        self.canvas_rect=QRectF(0,0,w,h)
        self.media_rect=QRectF((w-dw)*.5+(project.x if project.mode=='Manuel' else 0),
                             (h-dh)*.5+(project.y if project.mode=='Manuel' else 0),dw,dh)

    def raster_required(self, exporting=False):
        quality=self.p.export_filter if exporting else self.p.preview_filter
        aa=self.p.export_aa if exporting else self.p.preview_aa
        return (self.p.mesh_on or self.p.masks_on or quality!='Bilinéaire'
                or aa!=1 or any(self.p.color.values()) or (exporting and self.p.supersample!=1))

    def raster_image(self,image,dw,dh,exporting=False,interactive=False):
        quality=self.p.export_filter if exporting else self.p.preview_filter
        ss=self.p.supersample if exporting else 1
        aa=self.p.export_aa if exporting else self.p.preview_aa
        interactive=bool(interactive and not exporting)
        key=(dw,dh,image.width(),image.height(),quality,ss,aa,interactive)
        if self.raster_key!=key:
            self.raster=Raster(self.p,self.media_rect,dw,dh,image.width(),image.height(),quality,ss,aa,preview=not exporting,interactive=interactive)
            self.raster_key=key
        return self.raster.draw(self.draw_source(image))

    def draw_source(self,image):
        if self.p.flip_x or self.p.flip_y:image=image.mirrored(self.p.flip_x,self.p.flip_y)
        return apply_color(image,self.p.color) if any(self.p.color.values()) else image

    def paint(self, painter, image, target, exporting=False, render_limit=None):
        if not image.isNull() and self.raster_required(exporting):
            if exporting:
                dw,dh=max(2,round(target.width())),max(2,round(target.height()))
            else:
                dpr=painter.device().devicePixelRatioF()
                cap=render_limit or self.p.preview_res
                fac=min(dpr,cap/max(target.width(),target.height()))
                dw,dh=max(2,round(target.width()*fac)),max(2,round(target.height()*fac))
            painter.drawImage(target,self.raster_image(image,dw,dh,exporting))
            return
        painter.save()
        painter.setClipRect(target)
        painter.fillRect(target,Qt.GlobalColor.black)
        if not image.isNull():
            painter.translate(target.left(),target.top())
            painter.scale(target.width()/self.p.width,target.height()/self.p.height)
            painter.setWorldTransform(self.transform,True)
            painter.setClipRect(self.canvas_rect,Qt.ClipOperation.IntersectClip)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform,True)
            painter.drawImage(self.media_rect,self.draw_source(image))
        painter.restore()

    def frame(self, target, image):
        painter=QPainter(target)
        try:
            painter.fillRect(QRectF(0,0,target.width(),target.height()),Qt.GlobalColor.black)
            box=centered_viewport((self.p.width,self.p.height),(target.width(),target.height()))
            self.paint(painter,image,QRectF(*box),exporting=True)
        finally: painter.end()

def ff(name):
    value=shutil.which(name)
    if value:
        exe=Path(value)
        if os.name=='nt' and exe.parent.name.lower()=='shims':
            real=exe.parent.parent/'apps'/'ffmpeg'/'current'/'bin'/exe.name
            if real.is_file():return str(real)
        return value
    here=Path(__file__).parent/'bin'/(name+('.exe' if os.name=='nt' else ''))
    if here.is_file(): return str(here)
    raise RuntimeError(f'{name} introuvable. Ajoute-le au PATH ou dans bin.')

def probe(path,count=False):
    arg=[ff('ffprobe'),'-v','error']
    if count: arg+=['-count_frames']
    arg+=['-show_streams','-show_format','-of','json','-i',str(path)]
    done=sp.run(arg,check=False,capture_output=True,creationflags=NO_WINDOW,timeout=240)
    if done.returncode: raise RuntimeError(done.stderr.decode(errors='replace')[-1500:] or 'Média illisible.')
    return json.loads(done.stdout)

def media_info(path):
    data=probe(path)
    v=next((x for x in data['streams'] if x['codec_type']=='video' and not x.get('disposition',{}).get('attached_pic')),None)
    if not v: raise ValueError('Aucune piste vidéo.')
    raww,rawh=int(v['width']),int(v['height'])
    rotate=next((s.get('rotation',0) for s in v.get('side_data_list',[]) if 'rotation' in s),0)
    sar=v.get('sample_aspect_ratio') or '1:1'
    try: sar=Fraction(sar.replace(':','/')); sar=sar if 0<sar<=16 else Fraction(1)
    except (ValueError,ZeroDivisionError): sar=Fraction(1)
    if abs(int(rotate))%180==90: w,h=rawh,raww; sar=1/sar
    else: w,h=raww,rawh
    try: fps=Fraction(v['avg_frame_rate']); assert 0<fps<=1000
    except (ValueError,KeyError,ZeroDivisionError,AssertionError): fps=Fraction(30)
    try: nominal=Fraction(v.get('r_frame_rate','0/1'))
    except (ValueError,TypeError,ZeroDivisionError): nominal=fps
    stable=next((Fraction(x) for x in FPS_CHOICES if abs(float(Fraction(x)-nominal))<.006),None)
    cadence=stable if stable and abs(float(fps-stable))>.05 else fps
    def value(x,fallback=0.):
        try:return float(x)
        except (ValueError,TypeError):return fallback
    duration=value(v.get('duration'),value(data.get('format',{}).get('duration')))
    audio=[s for s in data['streams'] if s['codec_type']=='audio']
    return dict(v=v,w=w,h=h,sar=sar,fps=fps,nominal=nominal,rotation=rotate,cadence=cadence,duration=duration,audio=audio,
            start=value(v.get('start_time'),value(data.get('format',{}).get('start_time'))),
            format_start=value(data.get('format',{}).get('start_time')),value=value)

def exact(pipe,size):
    data=bytearray(size); pos=0
    while pos<size:
        n=pipe.readinto(memoryview(data)[pos:])
        if not n:
            if pos: raise RuntimeError('Image décodée incomplète.')
            return None
        pos+=n
    return data


def aac_compatible(a,p):
    return bool(a and a.get('codec_name')=='aac' and a.get('profile')=='LC' and
        str(a.get('sample_rate'))==str(p.export_pick.sample_rate) and a.get('channels')==p.export_pick.channels and
        0<int(a.get('bit_rate') or 0)<=p.audio_bitrate*1100)


# Validate only after explicit user action; no driver access at startup.
_hardware_validated={}
def nvenc_key(p):
    if p.bitrate_mode=='CBR':
        return None
    try:
        w,h=output_size(p.export_pick,(p.width,p.height),tuple(p.projector_size) if p.projector_size else None)
    except ValueError:
        return None
    if not (160<=w<=4096 and 64<=h<=2160 and w%2==0 and h%2==0):
        return None
    return (p.profile,codec_profile(p),p.level,p.bitrate_mode,p.bitrate,p.crf,p.output_fps or getattr(p,'_nvenc_fps','25'),w,h)

def hardware_ready(p):
    return _hardware_validated.get(nvenc_key(p))

def nvenc_ready(p):
    route=hardware_ready(p)
    return bool(route and route.kind=='nvenc')

def _check_hardware(p,route,key,exe,inspector):
    w,h=key[-2:]
    rate=key[-3]
    try:
        with tempfile.TemporaryDirectory(prefix='warp-hardware-') as d:
            target=str(Path(d)/'diagnostic.mp4')
            # Same color conversion and explicit hardware-only settings as export.
            cmd=[exe,'-hide_banner','-nostdin','-v','error',*hardware_input(route),
                 '-filter_threads','1','-f','lavfi','-i',f'testsrc2=s={w}x{h}:r={rate}',
                 '-frames:v','16','-an','-vf',encode_filter(route),*options(p,route),target]
            checked=sp.run(cmd,stdout=sp.DEVNULL,stderr=sp.DEVNULL,timeout=8,creationflags=NO_WINDOW)
            if checked.returncode: return False
            checked=sp.run([inspector,'-v','error','-select_streams','v:0','-show_streams',
                            '-of','json',target],capture_output=True,timeout=4,check=True,creationflags=NO_WINDOW)
            v=json.loads(checked.stdout)['streams'][0]
            expected='hevc' if p.profile=='h265' else 'h264'
            profile=codec_profile(p)
            acceptable=('Baseline','Constrained Baseline') if profile=='Baseline' else (profile,)
            return ((v.get('width'),v.get('height'))==(w,h) and v.get('codec_name')==expected
                and v.get('pix_fmt')=='yuv420p' and v.get('profile') in acceptable
                and int(v.get('nb_frames',0))==16 and Fraction(v['avg_frame_rate'])==Fraction(rate)
                and (not p.level or 0<v.get('level',999)<=chosen_level(p))
                and _hardware_bitrate_ok(p,v))
    except (OSError,ValueError,TypeError,KeyError,IndexError,sp.SubprocessError,RuntimeError,ZeroDivisionError):
        return False

def _hardware_bitrate_ok(p,v):
    bits=int(v.get('bit_rate') or 0)
    return bits>0 and (p.bitrate_mode=='CRF' or bits<=p.bitrate*1_250_000)

def validate_hardware(p,only_nvenc=False):
    key=nvenc_key(p)
    if key is None:
        return False,'CPU uniquement pour ce réglage.'
    _hardware_validated.pop(key,None)
    try:
        exe,inspector=ff('ffmpeg'),ff('ffprobe')
        detected=sp.run([exe,'-hide_banner','-encoders'],capture_output=True,timeout=5,
                         check=True,creationflags=NO_WINDOW)
        routes=hardware_candidates(p,detected.stdout.decode(errors='replace'))
    except (OSError,sp.SubprocessError,RuntimeError):
        return False,'Détection FFmpeg impossible. CPU conservé.'
    if only_nvenc: routes=[route for route in routes if route.kind=='nvenc']
    if not routes:
        return False,'Aucun encodeur matériel candidat pour ce réglage. CPU conservé.'
    for route in routes:
        if _check_hardware(p,route,key,exe,inspector):
            _hardware_validated[key]=route
            return True,f'MP4 de test vérifié : {route.label}. La case peut être cochée.'
    return False,'Aucun encodeur matériel n’a produit le MP4 attendu. CPU conservé.'

def validate_nvenc(p):
    return validate_hardware(p,only_nvenc=True)

def options(p,gpu):
    prof=codec_profile(p).lower()
    if gpu is True: gpu=Hardware('nvenc')
    codec=('libx265' if p.profile=='h265' else 'libx264')
    if gpu:
        return hardware_args(gpu,p,prof)
    arg=['-c:v',codec,'-profile:v',prof,'-preset','fast',
         '-movflags','+faststart','-threads','6']
    if p.profile=='h265':arg+=['-tag:v','hvc1']
    if p.level:arg+=['-level:v',p.level]
    maxrate=str(round(p.bitrate*1000))+'k';buf=str(round(p.bitrate*2000))+'k'
    if p.bitrate_mode=='CBR':
        arg+=['-b:v',maxrate,'-minrate',maxrate,'-maxrate',maxrate,'-bufsize',buf]
        if p.profile=='h264':arg+=['-x264-params','nal-hrd=cbr:force-cfr=1:filler=1:vbv-init=1']
    elif p.bitrate_mode=='VBR plafonné':
        arg+=['-b:v',str(round(p.bitrate*800))+'k','-maxrate',maxrate,'-bufsize',buf]
    else:arg+=['-crf',str(p.crf),'-maxrate',maxrate,'-bufsize',buf]
    if p.profile=='h265':
        param='pools=4:frame-threads=2'
        if p.bitrate_mode=='CBR':param+=':strict-cbr=1:hrd=1:vbv-init=1'
        arg+=['-x265-params',param]
    return arg

def codec_profile(p):
    return 'Main' if p.profile=='h265' else p.export_pick.profile

def chosen_level(p):
    if not p.level:return None
    return round(float(p.level)*(30 if p.profile=='h265' else 10))

def check_board(p,fps):
    if p.board not in ('Non renseigné','LS425','LS445','HD225 / HD1025'):
        raise ValueError('Modèle BrightSign non reconnu.')
    if p.board=='Non renseigné':return
    if (p.width,p.height) not in ((1920,1080),(3840,2160)):
        raise ValueError('Pour ce modèle, choisis le profil vérifié Full HD ou UHD ; aucune règle locale pour cette résolution.')
    if p.board=='LS425' and (p.width,p.height)==(3840,2160):
        raise ValueError('BrightSign LS425 : Full HD uniquement.')
    if (p.width,p.height)==(3840,2160) and p.profile!='h265':
        raise ValueError('Le profil prudent de ce modèle utilise HEVC pour l’UHD.')
    if float(fps)>60.001 or all(abs(float(fps-Fraction(x)))>.01 for x in FPS_CHOICES):
        raise ValueError('Cadence hors du profil BrightSign sélectionné : choisis une cadence standard.')
    if p.bitrate>20 or p.audio_bitrate>256:
        raise ValueError('Ce profil prudent plafonne les réglages à 20 Mb/s vidéo et 256 kb/s audio.')


def stable_bitstream(source,stream,m,mode,cancel):
    """Check moving two-second packet windows before copying a rate-locked stream."""
    if mode=='CRF':return True
    args=[ff('ffprobe'),'-v','error','-select_streams',str(stream),'-show_packets',
          '-show_entries','packet=dts_time,size','-of','csv=p=0','-i',str(source)]
    with sp.Popen(args,stdout=sp.PIPE,stderr=sp.DEVNULL,text=True,creationflags=NO_WINDOW) as child:
        sample=deque(); _, total, count = 0,0,0
        try:
            first=None
            for line in child.stdout:
                if cancel is not None and cancel.is_set():raise InterruptedError('Export annulé.')
                cells=line.strip().split(',')
                if len(cells)<2:continue
                try:t,size=float(cells[0]),int(cells[1])
                except ValueError:continue
                if first is None:first=t
                sample.append((t,size));total+=size
                while sample and sample[0][0]<t-2:
                    total-=sample.popleft()[1]
                if t-first<2:continue
                count+=1
                rate=total*4/1_000_000
                if rate>m*1.12 or mode=='CBR' and rate<m*.88:return False
            return child.wait()==0 and count>=2
        finally:
            if child.poll() is None:child.terminate()

def can_copy_video(p,info,fps,source,chosen,cancel):
    v=info['v']
    if not (p.direct_copy and not p.mesh_on and not p.masks_on and
        not (p.flip_x or p.flip_y or any(p.color.values())) and
        p.quad==BASE_QUAD and p.mode in ('Ajuster','Remplir','Étirer','Taille native') and
        p.supersample==1 and p.export_aa==1 and source.suffix.lower() in ('.mp4','.mov') and not info['rotation'] and info['sar']==1 and
        (info['w'],info['h'])==(p.width,p.height) and fps==info['fps']==info['nominal'] and
        v.get('pix_fmt')=='yuv420p' and v.get('codec_name')==('hevc' if p.profile=='h265' else 'h264') and
        v.get('profile')==codec_profile(p) and
        0<int(v.get('bit_rate') or 0)<=p.bitrate*1_100_000 and 0<int(v.get('nb_frames') or 0) and
        (not p.level or v.get('level',999)<=chosen_level(p)) and abs(info['start'])<.002):
        return False
    if chosen:
        if abs(info['value'](chosen.get('start_time'),0))>=.002 or abs(info['value'](chosen.get('duration'),-1)-info['duration'])>=.06:return False
    return stable_bitstream(source,v['index'],p.bitrate,p.bitrate_mode,cancel)

def export(project,out,progress=lambda *x:None,cancel=None,interval=None):
    use_gpu=hardware_ready(project) if project.encoder in ('Hardware','NVENC') else None
    if use_gpu and project.encoder=='NVENC' and use_gpu.kind!='nvenc':use_gpu=None
    try:return _export(project,out,progress,cancel,use_gpu,interval)
    except RuntimeError:
        if not use_gpu or (cancel is not None and cancel.is_set()):raise
        _hardware_validated.pop(nvenc_key(project),None)
        result=_export(project,out,progress,cancel,False,interval)
        result['gpu_fallback']=True
        return result

def _export(project,out,progress,cancel,gpu,interval=None):
    project.validate()
    if cancel is not None and cancel.is_set(): raise InterruptedError('Export annulé.')
    source=Path(project.media).resolve(strict=True)
    target=Path(out).resolve()
    if target.suffix.lower()!='.mp4' or target==source or target.exists():
        raise ValueError('Choisis un nouveau fichier MP4, différent de la source.')
    ow,oh=output_size(project.export_pick,(project.width,project.height),tuple(project.projector_size) if project.projector_size else None)
    info=media_info(source)
    if info['v'].get('color_transfer') in ('smpte2084','arib-std-b67'):
        raise ValueError('HDR détecté : convertis le master vers SDR avant ce premier export.')
    if project.audio>=len(info['audio']) and info['audio']: raise ValueError('Piste audio introuvable.')
    w,h=info['w'],info['h']; fps=Fraction(project.output_fps) if project.output_fps else info['cadence']; rate=f'{fps.numerator}/{fps.denominator}'
    check_board(replace(project,width=ow,height=oh),fps)
    settings=project.export_pick
    if project.board!='Non renseigné' and settings.audio_codec!='Sans son' and (settings.sample_rate!=48000 or settings.channels!=2):
        raise ValueError('Le profil prudent de ce BrightSign attend de l’AAC stéréo à 48 kHz.')
    partial=interval is not None
    duration=info['duration']
    start=0.
    if partial:
        start,end=map(Fraction,interval)
        if not 0<=start<end or float(start)>=duration:
            raise ValueError('La plage ne contient aucune image.')
        duration=min(end,Fraction(str(duration))+Fraction(1,1000))-start
        if duration<=0:raise ValueError('La plage ne contient aucune image.')
    # Limit the raw frames passed to the expensive warp stage even at EOF or across a cadence conversion.
    estimated=max(1,int(duration*fps+Fraction(1,1000)) if partial else int(duration*float(fps)+.5))
    if shutil.disk_usage(target.parent).free < max(128*1024**2,int(duration*(project.bitrate+2)*125000)):
        raise RuntimeError('Espace libre insuffisant pour cet export.')
    warp=Warp(project,w*float(info['sar']),h)
    image=QImage(ow,oh,QImage.Format.Format_RGB888)
    if image.isNull(): raise RuntimeError('Allocation de l’image de sortie impossible.')
    row=ow*3
    start_abs=info['start']+float(start)
    start_rel=max(0.,start_abs-info['format_start'])
    # Round down for FFmpeg's microsecond time base, not into the next source frame.
    seek=f'{math.floor(start_rel*1e6+1e-4)/1e6:.6f}'
    read_window=f'{float(duration)+max(.10,2/float(info["cadence"])):.8f}'
    source_window=['-ss',seek,'-t',read_window] if partial else []
    decode=[ff('ffmpeg'),'-hide_banner','-nostdin','-loglevel','error','-threads','3',
      *source_window,'-i',str(source),'-map',f"0:{info['v']['index']}",'-an','-sn','-dn',
      '-vf',f'setpts=PTS-STARTPTS,fps={rate}:start_time=0:round=near:eof_action=pass',
      *(['-frames:v',str(estimated)] if partial else []),
      '-pix_fmt','rgb24','-threads','2','-f','rawvideo','pipe:1']
    encode=[ff('ffmpeg'),'-hide_banner','-nostdin','-loglevel','error',*hardware_input(gpu),'-f','rawvideo','-pix_fmt','rgb24',
        '-s',f'{ow}x{oh}','-framerate',rate,'-i','pipe:0']
    chosen=info['audio'][project.audio] if project.audio>=0 and info['audio'] and settings.audio_codec!='Sans son' else None
    copied=not partial and (ow,oh)==(project.width,project.height) and can_copy_video(project,info,fps,source,chosen,cancel)
    audio_duration=info['value'](chosen.get('duration'),-1) if chosen else 0
    audio_shift=info['value'](chosen.get('start_time'),info['start'])-info['start'] if chosen else 0
    if partial and chosen and audio_duration<0:
        # Matroska reports an end timestamp in its DURATION stream tag.
        tag=next((v for k,v in chosen.get('tags',{}).items() if k.casefold()=='duration'),None)
        if tag:
            try:
                hh,mm,ss=tag.split(':')
                audio_duration=int(hh)*3600+int(mm)*60+float(ss)-info['start']-audio_shift
            except (ValueError,TypeError):pass
    silent_audio=bool(partial and chosen and (
        (audio_duration>=0 and info['start']+audio_shift+audio_duration<=start_abs)
        or info['start']+audio_shift>=start_abs+float(duration)))
    source_audio_rate=int((chosen or {}).get('sample_rate') or settings.sample_rate)
    if partial:audio_shift=max(0.,audio_shift-float(start))
    direct_audio=bool(not partial and project.audio_copy and aac_compatible(chosen,project) and abs(audio_shift)<.002
        and abs(audio_duration-info['duration'])<.04)
    if copied:
        encode=[ff('ffmpeg'),'-hide_banner','-nostdin','-loglevel','error','-i',str(source),
          '-map',f"0:{info['v']['index']}",'-c:v','copy','-movflags','+faststart']
        if project.profile=='h265':encode+=['-tag:v','hvc1']
        if chosen:encode+=['-map',f"0:{chosen['index']}"]
        else:encode+=['-an']
    elif chosen:
        if silent_audio:
            encode+=['-f','lavfi','-t',read_window,'-i',f'anullsrc=r={settings.sample_rate}:cl=stereo','-map','0:v:0','-map','1:a:0']
        else:
            encode+=[*source_window,'-i',str(source),'-map','0:v:0','-map',f"1:{chosen['index']}"]
    else:encode+=['-map','0:v:0','-an']
    if chosen:
        if direct_audio:
            encode+=['-c:a','copy']
        else:
            filters='asetpts=PTS-STARTPTS'
            if audio_shift>0.0005 and not silent_audio:filters+=f',adelay={round(audio_shift*source_audio_rate)}S:all=1'
            elif audio_shift<-.0005:filters+=f',atrim=start={-audio_shift:.8f},asetpts=PTS-STARTPTS'
            if not copied:filters+=',apad'
            encode+=['-af',filters,'-c:a','aac','-profile:a','aac_low','-ac',str(settings.channels),'-ar',str(settings.sample_rate),'-b:a',str(project.audio_bitrate)+'k']
        if not partial and not copied and not direct_audio:encode+=['-shortest']
    if partial:
        encode+=['-t',f'{float(Fraction(estimated,1)/fps):.8f}']
    if not copied:
        encode+=['-vf',encode_filter(gpu),
          '-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','-color_range','tv',*options(project,gpu)]
    # Temporary sibling: output is not visible until encoding and validation succeed.
    fd,tmp=tempfile.mkstemp(prefix='.warp-',suffix='.mp4',dir=target.parent)
    os.close(fd)
    procs=[]; start=time.monotonic(); last_frame=start; n=0
    def cancelled(): return cancel is not None and cancel.is_set()
    def abort_check():
        if cancelled(): raise InterruptedError('Export annulé.')
    from threading import Thread
    finished=__import__('threading').Event()
    def watchdog():
        while not finished.wait(.15):
            if cancelled() or (gpu and not copied and time.monotonic()-last_frame>40):
                for proc in procs:
                    if proc.poll() is None: proc.terminate()
                return
    watcher=Thread(target=watchdog,daemon=True);watcher.start()
    try:
        with tempfile.TemporaryFile() as err_d,tempfile.TemporaryFile() as err_e:
            try:
                if copied:
                    enc=sp.Popen(encode+['-y',tmp],stderr=err_e,creationflags=NO_WINDOW);procs.append(enc)
                    if enc.wait()!=0:raise RuntimeError('Échec de la copie des flux.')
                    n=int(info['v']['nb_frames'])
                else:
                    dec=sp.Popen(decode,stdout=sp.PIPE,stderr=err_d,creationflags=NO_WINDOW);procs.append(dec)
                    enc=sp.Popen(encode+['-y',tmp],stdin=sp.PIPE,stderr=err_e,creationflags=NO_WINDOW);procs.append(enc)
                    while True:
                        abort_check()
                        block=exact(dec.stdout,w*h*3)
                        if block is None: break
                        rgb=QImage(block,w,h,w*3,QImage.Format.Format_RGB888)
                        warp.frame(image,rgb)
                        view=image.constBits()
                        if image.bytesPerLine()==row: enc.stdin.write(view)
                        else:
                            stride=image.bytesPerLine()
                            enc.stdin.write(b''.join(view[y*stride:y*stride+row] for y in range(oh)))
                        n+=1; last_frame=time.monotonic()
                        if n==1 or n%8==0: progress(n,estimated,time.monotonic()-start)
                    enc.stdin.close();dec.stdout.close()
                    if dec.wait()!=0 or enc.wait()!=0 or n==0: raise RuntimeError('FFmpeg a interrompu le rendu.')
                abort_check()
            except (BrokenPipeError,RuntimeError) as e:
                abort_check()
                err_d.seek(0);err_e.seek(0)
                detail=(err_d.read(12000)+err_e.read(12000)).decode(errors='replace').strip()
                raise RuntimeError(detail[-2400:] or str(e)) from e
        result=probe(tmp)
        v=next(x for x in result['streams'] if x['codec_type']=='video')
        a=next((s for s in result['streams'] if s['codec_type']=='audio'),None)
        if (v['width'],v['height'])!=(ow,oh) or Fraction(v['avg_frame_rate'])!=fps or v.get('pix_fmt')!='yuv420p' or v.get('codec_name')!=('hevc' if project.profile=='h265' else 'h264'):
            raise RuntimeError('Le fichier de sortie ne respecte pas le profil.')
        expected_profile=codec_profile(project)
        if v.get('profile') not in ([expected_profile,'Constrained Baseline'] if expected_profile=='Baseline' else [expected_profile]) or (project.level and v.get('level',999)>chosen_level(project)):
            raise RuntimeError('Profil ou niveau vidéo hors du réglage demandé.')
        bits=int(v.get('bit_rate') or 0)
        if not bits or (project.bitrate_mode!='CRF' and bits>project.bitrate*1_250_000):
            raise RuntimeError('Débit moyen de sortie hors du réglage demandé.')
        if int(v.get('nb_frames',n))!=n or bool(a)!=bool(chosen):
            raise RuntimeError(f'Sortie incomplète : {v.get("nb_frames",n)}/{n} images, audio {bool(a)}/{bool(chosen)}.')
        if a and (a['codec_name']!='aac' or a.get('profile')!='LC' or int(a['sample_rate'])!=settings.sample_rate or int(a['channels'])!=settings.channels or abs(float(a['duration'])-n/float(fps))>max(.1,2/float(fps))):
            raise RuntimeError('La vérification de la piste audio a échoué.')
        abort_check()
        if target.exists(): raise FileExistsError('Le fichier de destination a été créé entre-temps.')
        # Use no-replace semantics, including on Windows removable drives.
        os.rename(tmp,target) if os.name=='nt' else os.link(tmp,target)
        progress(n,n,time.monotonic()-start)
        return dict(frames=n,fps=rate,duration=n/float(fps),audio=bool(a),route='Copie vidéo' if copied else (gpu.label if gpu else 'CPU'),video_mbps=bits/1_000_000)
    finally:
        finished.set()
        for proc in procs:
            if proc.poll() is None:
                proc.terminate()
                try:proc.wait(timeout=3)
                except sp.TimeoutExpired:proc.kill();proc.wait()
            for pipe in (proc.stdin,proc.stdout):
                if pipe and not pipe.closed:
                    try:pipe.close()
                    except OSError:pass
        watcher.join(timeout=.5)
        Path(tmp).unlink(missing_ok=True)

