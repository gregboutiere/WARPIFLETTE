"""FFmpeg hardware routes. Listing an encoder never proves it works on this host."""
from dataclasses import dataclass
from pathlib import Path
import sys

LABELS={'nvenc':'NVIDIA NVENC','qsv':'Intel Quick Sync','amf':'AMD AMF',
        'vaapi':'VA-API','videotoolbox':'Apple VideoToolbox'}

@dataclass(frozen=True)
class Hardware:
    kind: str
    device: str=''
    @property
    def label(self):
        return LABELS[self.kind]

def codec_name(route,p):
    return ('hevc' if p.profile=='h265' else 'h264')+'_'+route.kind

def drm_nodes():
    for path in sorted(Path('/dev/dri').glob('renderD*')):
        try:
            vendor=(Path('/sys/class/drm')/path.name/'device/vendor').read_text().strip()
        except OSError:
            vendor=''
        yield str(path),vendor

def hardware_candidates(p,listing,platform=None,nodes=None):
    if p.bitrate_mode=='CBR':
        return []
    platform=platform or sys.platform
    available={line.split()[1] for line in listing.splitlines()
               if len(line.split())>=2 and len(line.split()[0])==6 and line.split()[0].startswith('V')}
    if platform=='darwin':
        candidates=[Hardware('videotoolbox')]
    elif platform=='win32':
        candidates=[Hardware(kind) for kind in ('nvenc','qsv','amf')]
    elif platform.startswith('linux'):
        nodes=list(drm_nodes() if nodes is None else nodes)
        candidates=[Hardware('nvenc')]
        candidates += [Hardware('qsv',path) for path,vendor in nodes if vendor=='0x8086']
        candidates += [Hardware('vaapi',path) for path,vendor in nodes if vendor in ('0x1002','0x8086','')]
    else:
        candidates=[]
    # Do not silently substitute ICQ, QP or a target bitrate for the user's CRF/CQ option.
    return [route for route in candidates if codec_name(route,p) in available
            and (route.kind=='nvenc' or p.bitrate_mode=='VBR plafonné')]

def hardware_input(route):
    if not route:return []
    if route.kind=='vaapi':
        return ['-init_hw_device',f'vaapi=warp:{route.device}','-filter_hw_device','warp']
    if route.kind=='qsv' and route.device:
        return ['-init_hw_device',f'vaapi=warpva:{route.device}',
                '-init_hw_device','qsv=warp@warpva','-filter_hw_device','warp']
    return []

def encode_filter(route):
    chain='scale=out_color_matrix=bt709:out_range=tv'
    if route and (route.kind=='vaapi' or (route.kind=='qsv' and route.device)):
        return chain+',format=nv12,hwupload'+('=extra_hw_frames=32' if route.kind=='qsv' else '')
    if route and route.kind=='qsv':
        return chain+',format=nv12'
    return chain+',format=yuv420p'

def hardware_args(route,p,prof):
    kind=route.kind
    if p.bitrate_mode not in ('CRF','VBR plafonné') or (p.bitrate_mode=='CRF' and kind!='nvenc'):
        raise ValueError('Mode de débit non pris en charge par cet encodeur matériel.')
    if kind=='vaapi' and prof=='baseline':prof='constrained_baseline'
    arg=['-c:v',codec_name(route,p),'-profile:v',prof,'-movflags','+faststart','-threads','6']
    if p.profile=='h265':arg+=['-tag:v','hvc1']
    if p.level:arg+=['-level:v',p.level]
    maxrate=str(round(p.bitrate*1000))+'k'
    buf=str(round(p.bitrate*2000))+'k'
    if kind=='nvenc':
        arg+=['-preset','p4','-rc','vbr']
    elif kind=='amf':
        arg+=['-rc','vbr_peak']
    elif kind=='vaapi':
        arg+=['-rc_mode','VBR']
    elif kind=='videotoolbox':
        arg+=['-allow_sw','0']
    if p.bitrate_mode=='CRF':
        arg+=['-cq',str(p.crf),'-b:v','0']
    else:
        arg+=['-b:v',str(round(p.bitrate*800))+'k']
    return arg+['-maxrate',maxrate,'-bufsize',buf]
