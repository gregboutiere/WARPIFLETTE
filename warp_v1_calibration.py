"""Versioned JSON for project calibration independent of the source and export."""
from copy import deepcopy
from dataclasses import fields, replace
import json
import math
import os
from pathlib import Path
import tempfile

from warp_v1_color import validate_color

FORMAT = 'warpiflette.calibration'
VERSION = 1
LIMIT = 256 * 1024
REQUIRED = ('width','height','quad','mode','zoom','x','y','mesh_on','mesh_offset',
            'mesh_n','mesh_points','masks_on','masks')
OPTIONAL = ('color','point_locks','flip_x','flip_y')
KEYS = REQUIRED + OPTIONAL

def _name(name):
    if not isinstance(name,str):
        raise ValueError('Nom de calibration invalide.')
    name=name.strip()
    if not 1<=len(name)<=120 or not name.isprintable():
        raise ValueError('Le nom doit contenir 1 à 120 caractères imprimables.')
    return name

def _points(value):
    return isinstance(value,list) and all(
        isinstance(p,list) and len(p)==2 and all(type(x) in (int,float) and math.isfinite(x) and abs(x)<=4 for x in p)
        for p in value)

def _checked_data(data):
    if not isinstance(data,dict) or not set(REQUIRED)<=data.keys() or set(data)-set(KEYS):
        raise ValueError('Paramètres de calibration manquants ou inconnus.')
    if any(type(data[s]) is not bool for s in ('mesh_on','masks_on')) or not _points(data['quad']) or not _points(data['mesh_points']):
        raise ValueError('Points ou options de calibration invalides.')
    out=deepcopy(data)
    if 'color' in out:
        out['color']=validate_color(out['color'])
    if 'point_locks' in out and not isinstance(out['point_locks'],dict):
        raise ValueError('Verrouillage des points invalide.')
    if any(type(out.get(k,False)) is not bool for k in ('flip_x','flip_y')):
        raise ValueError('Retournement invalide.')
    return out

def from_project(project):
    project.validate()
    return _checked_data({key:getattr(project,key) for key in KEYS if hasattr(project,key)})

def apply_calibration(project,data):
    data=_checked_data(data)
    names={f.name for f in fields(project)}
    # Older files may not have optional V1 fields; reset them rather than mixing calibrations.
    for key in OPTIONAL:
        if key in names:
            data.setdefault(key,False if key in ('flip_x','flip_y') else {})
    try:
        return replace(project,**{key:value for key,value in data.items() if key in names}).validate()
    except (TypeError, ValueError, KeyError, ArithmeticError, IndexError) as exc:
        raise ValueError('Géométrie de calibration invalide : '+str(exc)) from exc

def _unique_pairs(pairs):
    out={}
    for key,val in pairs:
        if key in out:
            raise ValueError('Clé dupliquée dans la calibration.')
        out[key]=val
    return out

def _constant(_):
    raise ValueError('Nombre non fini dans la calibration.')

def load_calibration(path):
    from warp_core import Project
    with Path(path).open('rb') as f:
        blob=f.read(LIMIT+1)
    if len(blob)>LIMIT:
        raise ValueError('Fichier de calibration trop volumineux.')
    try:
        data=json.loads(blob.decode('utf-8'),object_pairs_hook=_unique_pairs,parse_constant=_constant)
    except (UnicodeError, RecursionError) as exc:
        raise ValueError('Fichier de calibration JSON invalide.') from exc
    if not isinstance(data,dict) or set(data)!={'format','version','name','calibration'} or data['format']!=FORMAT or type(data['version']) is not int or data['version']!=VERSION:
        raise ValueError('Version du fichier de calibration non prise en charge.')
    name=_name(data['name'])
    settings=_checked_data(data['calibration'])
    apply_calibration(Project(),settings)
    return name,settings

def _save(path,name,data,overwrite):
    target=Path(path)
    blob=(json.dumps({'format':FORMAT,'version':VERSION,'name':_name(name),'calibration':_checked_data(data)},
                     ensure_ascii=False,allow_nan=False,indent=2)+'\n').encode('utf-8')
    if len(blob)>LIMIT:
        raise ValueError('Fichier de calibration trop volumineux.')
    fd,tmp=tempfile.mkstemp(prefix='.warp-calibration-',suffix='.part',dir=target.parent)
    try:
        with os.fdopen(fd,'wb') as f:
            f.write(blob)
            f.flush()
            os.fsync(f.fileno())
        if overwrite:
            os.replace(tmp,target)
        elif os.name=='nt':
            os.rename(tmp,target)  # On Windows rename is no-replace (including FAT/exFAT).
        else:
            os.link(tmp,target)
    finally:
        Path(tmp).unlink(missing_ok=True)
    return target

def save_calibration(path,name,project,overwrite=False):
    return _save(path,name,from_project(project),overwrite)

def duplicate_calibration(source,target,name,overwrite=False):
    _,data=load_calibration(source)
    return _save(target,name,data,overwrite)
