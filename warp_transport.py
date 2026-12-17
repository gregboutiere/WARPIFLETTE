"""Source-frame coordinates shared by the timeline and bounded exports."""
from fractions import Fraction
import math,re

def rate_for(info):
    return Fraction(info.get('cadence') or info.get('fps') or 25)

def count_for(info):
    rate=rate_for(info)
    n=info.get('v',{}).get('nb_frames')
    if str(n).isdigit() and int(n)>0 and rate==info.get('fps')==info.get('nominal'):
        return int(n)
    return max(1,math.ceil(Fraction(str(info.get('duration',0)))*rate-Fraction(1,1000)))

def label(frame,rate):
    nominal=max(1,round(rate))
    t,f=divmod(max(0,frame),nominal)
    h,r=divmod(t,3600);m,s=divmod(r,60)
    return f'{h:02}:{m:02}:{s:02}:{f:02}'

def parse(text,rate):
    pieces=re.fullmatch(r'(\d{2,}):(\d{2}):(\d{2}):(\d{2,})',text.strip())
    if not pieces:raise ValueError('Saisis le timecode au format HH:MM:SS:FF.')
    h,m,s,f=map(int,pieces.groups());nominal=max(1,round(rate))
    if m>=60 or s>=60 or f>=nominal:raise ValueError('Timecode hors limites pour cette cadence.')
    return ((h*60+m)*60+s)*nominal+f

def export_span(mode,head,first,last,info):
    if mode=='all':return None
    fps=rate_for(info);whole=count_for(info)
    if mode=='range':
        first=max(0,min(first,whole-1));last=max(first+1,min(last,whole))
        return Fraction(first,1)/fps,Fraction(last,1)/fps
    start=Fraction(max(0,min(head,whole-1)),1)/fps
    return start,min(start+10,Fraction(whole,1)/fps)
