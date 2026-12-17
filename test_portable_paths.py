from pathlib import Path
from tempfile import TemporaryDirectory
from warp_core import Project
from warp_v1_io import portable_project,locate_media,atomic_save

with TemporaryDirectory(prefix="warp déplacé ") as temp:
    root=Path(temp).resolve()
    (root/'Médias').mkdir()
    media=root/'Médias'/'été 01.mov'
    media.write_bytes(b'original')
    p=Project(media=str(media))
    project=root/'Séance.warpiflette'
    atomic_save(portable_project(p,project),project)
    assert p.media==str(media)
    assert Project.load(project).media=='Médias/été 01.mov'
    assert locate_media(Project.load(project).media,project)==(media,False)
    assert locate_media(r'Médias\\été 01.mov',project)==(media,False)
    sibling=root/'été 01.mov';sibling.touch()
    assert locate_media(r'D:\\ancien\\été 01.mov',project)==(sibling,True)
    assert locate_media(str(media),project)==(media,False)
    assert locate_media('absent.mp4',project)==(None,True)
print('Chemins natifs, relatifs, Windows transférés et médias manquants : OK')
