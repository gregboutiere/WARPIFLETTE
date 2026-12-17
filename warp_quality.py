"""Preflight and technical export reports; never assert perceptual sync or device support."""
from fractions import Fraction
from pathlib import Path
import json
import shutil
import subprocess as sp

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QMessageBox, QPlainTextEdit, QVBoxLayout

from warp_core import NO_WINDOW, ff, codec_profile, chosen_level, check_board
from warp_export_settings import output_size, SAFE_HD, SAFE_UHD


def number(value, default=0):
    try:
        v = float(value)
        return v if float('-inf') < v < float('inf') else default
    except (TypeError, ValueError):
        return default


def duration_text(value):
    if value is None:
        return 'non renseignée'
    ms = round(float(value)*1000)
    hours, ms = divmod(ms, 3_600_000)
    minutes, ms = divmod(ms, 60_000)
    seconds, ms = divmod(ms, 1000)
    return f'{hours:02}:{minutes:02}:{seconds:02}.{ms:03}'


def size_text(value):
    if value is None:
        return 'non disponible'
    for label, unit in [('Gio', 1024**3), ('Mio', 1024**2), ('Kio', 1024)]:
        if value >= unit:
            return f'{value/unit:,.1f} {label}'.replace(',', ' ').replace('.', ',')
    return f'{round(value)} octets'


def rate_text(value):
    if value:
        f=Fraction(value)
        return f'{float(f):.3f} i/s ({f})'
    return 'non renseignée'


def export_plan(project, out, info, interval=None, png=False):
    """Snapshot preflight with the actual output path (disk space may vary by mount)."""
    q=project.export_pick
    ow,oh=output_size(q,(project.width,project.height),tuple(project.projector_size) if project.projector_size else None)
    destination=Path(out).resolve()
    try: free=shutil.disk_usage(destination.parent).free
    except OSError: free=None
    plan=dict(png=png,size=(ow,oh),free=free,path=str(destination),profile_name=q.name,
              board=project.board,quality=f'{project.export_filter} · AA ×{project.export_aa} · suréchantillonnage ×{project.supersample:g}')
    if png:
        plan.update(frames=1,duration=None,estimated=ow*oh*3*1.01+4096,estimate_kind='borne indicative RGB 8 bits, compression sans perte')
        return plan
    if not info or not number(info.get('duration')):
        raise ValueError('Durée du média inconnue.')
    fps=Fraction(project.output_fps) if project.output_fps else Fraction(info['cadence'])
    dur=Fraction(str(info['duration']))
    if interval is not None:
        start,end=map(Fraction,interval)
        dur=min(end,dur+Fraction(1,1000))-start
    if dur<=0: raise ValueError('La plage ne contient aucune image.')
    frames=max(1,int(dur*fps+Fraction(1,1000) if interval is not None else dur*fps+Fraction(1,2)))
    tracks=info.get('audio') or []
    if tracks and project.audio>=len(tracks): raise ValueError('Piste audio introuvable.')
    a=tracks[project.audio] if project.audio>=0 and tracks and q.audio_codec!='Sans son' else None
    nominal=project.bitrate
    if project.bitrate_mode=='CRF':
        ratio=(ow*oh)/max(1,info['w']*info['h'])
        source_rate=number(info.get('v',{}).get('bit_rate'))/1e6
        if source_rate: nominal=max(.1,source_rate*ratio)
        note='ordre de grandeur : CRF dépend fortement du contenu'
    elif project.bitrate_mode=='CBR':
        note='estimation au débit cible'
    else:
        note='estimation au plafond VBR, hors variations de conteneur'
    total=((nominal*1e6)+(project.audio_bitrate*1000 if a else 0))*float(Fraction(frames)/fps)/8
    plan.update(frames=frames,duration=dur,estimated=1.02*total,estimate_kind=note,
                fps=fps,codec='hevc' if project.profile=='h265' else 'h264',
                profile=codec_profile(project),level=project.level,level_max=chosen_level(project),
                mode=project.bitrate_mode,video_mbps=project.bitrate,crf=project.crf,
                encoder=getattr(project,'_encoder_label',project.encoder),may_copy=bool(project.direct_copy and interval is None),
                audio=bool(a),sample_rate=q.sample_rate,channels=q.channels,audio_kbps=project.audio_bitrate,
                audio_may_copy=bool(project.audio_copy and interval is None))
    return plan


def preflight_text(p):
    w,h=p['size']
    lines=[f'Destination : {p["path"]}',f'Résolution : {w} × {h}',f'Images : {p["frames"]}'+('' if p['png'] else ' (estimé)'),
           f'Durée : {duration_text(p["duration"])}' if not p['png'] else 'Durée : image fixe',
           f'Poids estimé : {size_text(p["estimated"])} ({p["estimate_kind"]})',
           f'Espace disponible à destination : {size_text(p["free"])}',f'Qualité de rendu : {p["quality"]}']
    if p['free'] is not None and p['free'] < p['estimated']:
        lines.append('Attention : l’estimation dépasse l’espace disponible.')
    if p['png']: return '\n'.join(lines+['Encodage : PNG sans perte, pas de piste audio.'])
    mode=f'CRF {p["crf"]}' if p['mode']=='CRF' else f'{p["mode"]} {p["video_mbps"]:g} Mb/s'
    audio=f'AAC-LC, {p["sample_rate"]/1000:g} kHz, {p["channels"]} canal(aux), {p["audio_kbps"]} kb/s' if p['audio'] else 'sans son'
    if p['audio'] and p['audio_may_copy']: audio+=' (copie si admissible)'
    return '\n'.join(lines+[f'Cadence : {rate_text(p["fps"])}',
        f'Vidéo : MP4 / {p["codec"].upper()}, {p["profile"]}, niveau {p["level"] or "auto"}, YUV 4:2:0 8 bits',
        f'Encodage : {mode}, {p["encoder"]}'+(' (copie vidéo si admissible)' if p['may_copy'] else ''),
        f'Audio : {audio}', f'Preset : {p["profile_name"]}'])


def report_data(path, plan, result, probe):
    v=next(s for s in probe.get('streams',[]) if s.get('codec_type')=='video' and not s.get('disposition',{}).get('attached_pic'))
    a=next((s for s in probe.get('streams',[]) if s.get('codec_type')=='audio'),None)
    fmt=probe.get('format',{})
    wh=tuple(int(v.get(key) or 0) for key in ('width','height'))
    vduration=number(v.get('duration'),None); aduration=number(a.get('duration'),None) if a else None
    try: fps=Fraction(v.get('avg_frame_rate') or '0/1')
    except (ValueError,TypeError,ZeroDivisionError): fps=None
    video_kbps=number(v.get('bit_rate'))/1000; audio_kbps=number(a.get('bit_rate'))/1000 if a else 0
    is_mp4='mp4' in fmt.get('format_name','').split(',')
    codec=v.get('codec_name','inconnu'); level=number(v.get('level'),-1)
    prof=v.get('profile','inconnu')
    level_display=f'{level/(30 if codec=="hevc" else 10):.1f}' if codec in ('hevc','h264') and level>0 else 'non renseigné'
    pix=v.get('pix_fmt','inconnu')
    lines=[
        f'Résolution : {wh[0]} × {wh[1]}',
        f'Vidéo / image : {codec.upper()} · profil {prof} · niveau {level_display}',
        f'Format de pixels : {pix}',
        f'Cadence : {rate_text(fps) if not plan["png"] else "sans objet (image fixe)"}',
        f'Nombre d’images : {v.get("nb_frames") or result.get("frames") or (1 if plan["png"] else "non renseigné")}',
        f'Débit vidéo moyen : {f"{video_kbps/1000:.3f} Mb/s" if video_kbps else "non renseigné"}',
        f'Durée vidéo : {duration_text(vduration)}',
        f'Poids réel : {size_text(Path(path).stat().st_size)}',
    ]
    if result.get('route'): lines.append('Chemin réellement utilisé : '+result['route'])
    a_name=a.get('codec_name','inconnu') if a else None
    a_profile=a.get('profile','inconnu') if a else None
    a_hz=int(number(a.get('sample_rate'))) if a else None
    a_channels=int(number(a.get('channels'))) if a else None
    if a:
        lines.extend([f'Audio : {a_name.upper()} · {a_profile} · {a_hz} Hz · {a_channels} canal(aux)',
                      f'Débit audio moyen : {f"{audio_kbps:.1f} kb/s" if audio_kbps else "non renseigné"}',
                      f'Durée audio : {duration_text(aduration)}'])
    else: lines.append('Audio : aucune piste')
    failures=[]
    unavailable=[]
    def check(ok,name):
        if not ok: failures.append(name)
    check(wh==plan['size'],'résolution')
    if plan['png']:
        check(codec=='png','format PNG'); check(not a,'absence audio')
    else:
        check(is_mp4,'conteneur MP4')
        check(codec==plan['codec'],'codec vidéo')
        check(pix=='yuv420p','YUV 4:2:0 8 bits')
        check(prof in (('Baseline','Constrained Baseline') if plan['profile']=='Baseline' else (plan['profile'],)),'profil vidéo')
        check(fps==plan['fps'],'cadence')
        if plan['level_max'] is not None: check(0<level<=plan['level_max'],'niveau demandé')
        if result.get('frames') and v.get('nb_frames'):
            check(int(result['frames'])==int(v['nb_frames']),'nombre d’images rendues')
        if plan['mode']!='CRF':
            if not video_kbps:
                unavailable.append('débit vidéo moyen')
            elif plan['mode']=='CBR':
                # Only average bit rate, with tolerance for muxed-frame rounding
                # and start/end transients on very short clips. Not a CBR proof.
                nominal=1000*plan['video_mbps']; delta=max(.05, min(.25, .075/max(.01,vduration or .01)))
                check(abs(video_kbps-nominal)<=delta*nominal,'débit moyen par rapport à la cible CBR')
            else:
                check(video_kbps<=1250*plan['video_mbps'],'débit moyen par rapport au plafond VBR (tolérance 25 %)')
        check(bool(a)==plan['audio'],'présence audio')
        if a and plan['audio']:
            check((a_name,a_profile,a_hz,a_channels)==('aac','LC',plan['sample_rate'],plan['channels']),'format audio')
            if not audio_kbps: unavailable.append('débit audio moyen')
            elif audio_kbps>1.25*plan['audio_kbps'] and not plan['audio_may_copy']:
                check(False,'débit moyen audio au-dessus de la cible')
        if a and vduration is not None and aduration is not None and fps:
            check(abs(vduration-aduration)<=max(.1,2/float(fps)),'longueur des pistes audio et vidéo')
    state='Écart : '+', '.join(failures) if failures else 'cohérents sur les champs mesurés'
    lines.append(f'Paramètres demandés : {state}.')
    if unavailable: lines.append('Données absentes : '+', '.join(unavailable)+'.')
    name=plan['profile_name']
    bright=name in (SAFE_HD,SAFE_UHD)
    named_board=plan['board']!='Non renseigné'
    if not plan['png'] and (bright or named_board):
        device=[]
        if named_board and fps:
            from types import SimpleNamespace
            try:
                check_board(SimpleNamespace(board=plan['board'],width=wh[0],height=wh[1],
                    profile='h265' if codec=='hevc' else codec,bitrate=plan['video_mbps'],
                    audio_bitrate=plan['audio_kbps']),fps)
            except ValueError as exc:
                device.append(str(exc))
        if bright:
            expected_size=(1920,1080) if name==SAFE_HD else (3840,2160)
            expected_video=('h264','High') if name==SAFE_HD else ('hevc','Main')
            if not (wh==expected_size and (codec,prof)==expected_video and pix=='yuv420p' and is_mp4):
                device.append('conteneur ou format vidéo hors du preset')
            if not a: device.append('piste AAC-LC stéréo 48 kHz absente')
            elif (a_name,a_profile,a_hz,a_channels)!=('aac','LC',48000,2):
                device.append('audio hors du preset')
        label=name if bright else plan['board']
        if failures or device:
            lines.append(f'{label} : écart technique'+(' ('+' ; '.join(device)+')' if device else '')+'.')
        elif unavailable:
            lines.append(f'{label} : contrôle partiel, certaines valeurs ne sont pas mesurées.')
        else:
            lines.append(f'{label} : champs techniques mesurés cohérents.')
    if not plan['png']:
        lines.append('FFprobe mesure les métadonnées et les débits moyens. Cela ne valide ni la constance du débit, ni la synchro perceptuelle, ni la lecture sur un BrightSign réel.')
    return '\n'.join(lines)


def inspect_export(path,plan,result):
    """Run on the export worker; a report failure must never masquerade as an export failure."""
    try:
        probe=sp.run([ff('ffprobe'),'-v','error','-show_format','-show_streams','-of','json','-i',str(path)],
                     capture_output=True,check=True,creationflags=NO_WINDOW,timeout=12)
        return report_data(path,plan,result,json.loads(probe.stdout))
    except (OSError,ValueError,TypeError,KeyError,StopIteration,sp.SubprocessError,RuntimeError) as err:
        return f'Fichier écrit, rapport FFprobe indisponible ({type(err).__name__}).'


def confirm_export_plan(parent,plan):
    answer=QMessageBox.question(parent,'Avant export',preflight_text(plan),
                  QMessageBox.StandardButton.Ok|QMessageBox.StandardButton.Cancel,QMessageBox.StandardButton.Ok)
    return answer==QMessageBox.StandardButton.Ok


def show_export_report(parent,path,report):
    dialog=QDialog(parent)
    dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    dialog.setWindowTitle('Rapport technique d’export')
    dialog.resize(640,460)
    layout=QVBoxLayout(dialog)
    body=QPlainTextEdit(report,dialog);body.setReadOnly(True);layout.addWidget(body)
    buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Close,dialog);layout.addWidget(buttons)
    destination=Path(path).resolve()
    def reveal(item):
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(item))):
            QMessageBox.warning(dialog,'WARPIFLETTE','Impossible d’ouvrir : '+str(item))
    for title,item in [('Ouvrir le fichier',destination),('Ouvrir le dossier de destination',destination.parent)]:
        button=buttons.addButton(title,QDialogButtonBox.ButtonRole.ActionRole)
        button.clicked.connect(lambda _checked=False,item=item:reveal(item))
    buttons.rejected.connect(dialog.close)
    dialog.show()
    return dialog

