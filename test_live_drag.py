"""Sustained native Qt drag of a mesh vertex with clean output enabled."""
from statistics import median
from time import perf_counter,sleep
from PySide6.QtCore import QPointF
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
from warpiflette import Main
from warp_geometry import preview_inverse

app=QApplication([])
u=Main();u.confirm_leave=lambda:True;u.autosave=lambda:None;u.autosave=lambda:None
u.show();u.output.resize(1200,675);u.output.show()
u.edit_mode='Mesh'
p=u.p
p.quad=[[.08,.06],[.96,.05],[.91,.96],[.09,.92]]
p.mesh_on=True
p.mesh_points[1]=[.5,-.05]
p.masks_on=True;p.masks=[dict(points=[[.66,.25],[.80,.29],[.76,.46],[.63,.40]],enabled=True,invert=False,feather=36)]
u.sync();u.tick()
def wait(pred):
    end=perf_counter()+4
    while perf_counter()<end:
        app.processEvents()
        if pred():return
        sleep(.008)
    assert pred()
v=u.preview
try:
    views=(v,u.output)
    wait(lambda:all(not x.rendered.isNull() for x in views))
    pos=v.pts()[4]
    QTest.mousePress(v,Qt.MouseButton.LeftButton,pos=pos.toPoint())
    seen=[set(),set()]
    for i in range(70):
        sign=i if i<36 else 72-i
        QTest.mouseMove(v,(pos+QPointF(sign*.62,sign*.31)).toPoint())
        app.processEvents();sleep(.016);app.processEvents()
        for x,keys in zip(views,seen):keys.add(x.rendered.cacheKey())
    assert v.drag and all(len(k)>=5 for k in seen),(len(seen[0]),len(seen[1]))
    assert all(x.request_key[-1] for x in views)
    QTest.mouseRelease(v,Qt.MouseButton.LeftButton,pos=(pos+QPointF(4,2)).toPoint())
    wait(lambda:all(not x.in_flight and not x.request_key[-1] and x.request_key[1][-1]==u.geo_revision for x in views))
    assert p.mesh_points[4]!=[.5,.5]
    assert u.history(False) is None and p.mesh_points[4]==[.5,.5]
    stats=[]
    for interactive in (False,True):
        data=[]
        for i in range(6):
            points=list(map(tuple,p.mesh_points));points[4]=(.501+.001*i,.51)
            t=perf_counter();inv=preview_inverse(3,tuple(points),interactive);data.append((perf_counter()-t)*1000)
        stats.append(median(data))
    print('Frames rendered without releasing mouse:',*[len(k) for k in seen])
    print(f'New mesh inverse while dragging, median {stats[0]:.1f} -> {stats[1]:.1f} ms; full quality restored')
finally:
    u.close();app.processEvents()
