"""Platform-independent dispatch/fallback checks; no device initialization."""
from pathlib import Path
from unittest.mock import patch
from warp_encoder import Hardware,hardware_candidates,encode_filter,hardware_args,hardware_input
from warp_core import Project,export,validate_hardware,hardware_ready,nvenc_ready,_hardware_validated
import subprocess
import warp_core

listing='\n'.join(' V..... h264_'+s for s in ('nvenc','qsv','amf','vaapi','videotoolbox'))
p=Project(bitrate_mode='VBR plafonné')
assert [r.kind for r in hardware_candidates(p,listing,'win32')]==['nvenc','qsv','amf']
assert [r.kind for r in hardware_candidates(p,listing,'darwin')]==['videotoolbox']
nodes=[('/dev/dri/renderD128','0x8086'),('/dev/dri/renderD129','0x1002')]
routes=hardware_candidates(p,listing,'linux',nodes)
assert [r.kind for r in routes]==['nvenc','qsv','vaapi','vaapi']
assert 'hwupload' in encode_filter(routes[1]) and 'qsv=warp@warpva' in hardware_input(routes[1])
assert '-allow_sw' in hardware_args(Hardware('videotoolbox'),p,'high')
assert 'vbr_peak' in hardware_args(Hardware('amf'),p,'high')
assert 'constrained_baseline' in hardware_args(routes[-1],p,'baseline')
assert hardware_candidates(Project(bitrate_mode='CBR'),listing,'win32')==[]
assert [r.kind for r in hardware_candidates(Project(bitrate_mode='CRF'),listing,'win32')]==['nvenc']
assert hardware_candidates(p,' V..... h264','darwin')==[]

with patch.object(warp_core,'ff',side_effect=lambda n:n),\
     patch.object(warp_core.sp,'run',return_value=subprocess.CompletedProcess([],0,listing.encode())),\
     patch.object(warp_core,'hardware_candidates',return_value=routes),\
     patch.object(warp_core,'_check_hardware',side_effect=[False,True]) as probe:
    assert validate_hardware(p)[0] and probe.call_count==2
assert hardware_ready(p)==routes[1] and not nvenc_ready(p)
assert hardware_ready(Project(bitrate_mode='CBR')) is None
p.encoder='Hardware'
with patch.object(warp_core,'_export',side_effect=[RuntimeError('test'),{'route':'CPU'}]) as render:
    assert export(p,Path('unused'))=={'route':'CPU','gpu_fallback':True}
    assert [call.args[4] for call in render.call_args_list]==[routes[1],False]
assert not _hardware_validated
print('Dispatch par OS, réglages, vérification simulée et secours CPU : OK')
