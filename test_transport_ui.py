"""UI acceptance for transport icons, layout and shortcut isolation."""
from PySide6.QtCore import QPoint,Qt,QSize
from PySide6.QtMultimedia import QMediaPlayer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from warpiflette import Main,STYLE

app=QApplication([])
app.setStyle('Fusion');app.setStyleSheet(STYLE)
u=Main();u.confirm_leave=lambda:True;u.autosave=lambda:None;u.autosave=lambda:None
u.show();u.activateWindow();app.processEvents()
try:
    b=u.transport_strip
    buttons=(u.play,u.prev_frame,u.next_frame,u.in_btn,u.out_btn,u.all_btn,u.mute_btn,u.loop_btn,u.range_loop)
    assert all(x.size()==QSize(34,34) and not x.text() and x.toolTip() and x.accessibleName() for x in buttons)
    for x in buttons:
        glyph=x.icon().pixmap(QSize(30,30)).toImage()
        pixels=sum(glyph.pixelColor(i,j).alpha()>0 for i in range(30) for j in range(30))
        assert pixels>=30,(x.property('glyph'),pixels)
    u.sync_play_glyph(QMediaPlayer.PlaybackState.PlayingState);assert u.play.property('glyph')=='pause'
    u.sync_play_glyph(QMediaPlayer.PlaybackState.PausedState);assert u.play.property('glyph')=='play'
    u.preview.setFocus()
    QTest.keyClick(u.preview,Qt.Key.Key_M);assert u.audio.isMuted() and u.mute_btn.isChecked() and u.mute_btn.property('glyph')=='mute'
    QTest.keyClick(u.preview,Qt.Key.Key_M);assert not u.audio.isMuted() and u.mute_btn.property('glyph')=='sound'
    previous=u.loop_btn.isChecked();QTest.keyClick(u.preview,Qt.Key.Key_L)
    assert u.loop_btn.isChecked()!=previous
    QTest.keyClick(u.preview,Qt.Key.Key_L,Qt.KeyboardModifier.ShiftModifier)
    assert u.range_loop.isChecked() and not u.loop_btn.isChecked()
    QTest.keyClick(u.preview,Qt.Key.Key_L);assert not u.range_loop.isChecked()
    u.volume.setFocus()
    x=u.p.quad[0][0];level=u.volume.value()
    QTest.keyClick(u.volume,Qt.Key.Key_Right)
    assert u.p.quad[0][0]>x and u.volume.value()==level
    w=u.w.value();n=u.p.quad[0][1]
    QTest.keyClick(u.w,Qt.Key.Key_Down)
    assert u.w.value()==w and u.p.quad[0][1]>n
    q=u.p.quad
    called=[];u.toggle=lambda:called.append(1)
    QTest.keyClick(u.volume,Qt.Key.Key_Space);assert called==[1]
    pos=u.preview.area().center().toPoint()
    QTest.keyPress(u.volume,Qt.Key.Key_Space)
    QTest.mousePress(u.preview,Qt.MouseButton.LeftButton,pos=pos)
    QTest.mouseMove(u.preview,pos+QPoint(36,12));QTest.mouseRelease(u.preview,Qt.MouseButton.LeftButton,pos=pos+QPoint(36,12))
    QTest.keyRelease(u.preview,Qt.Key.Key_Space)
    assert called==[1] and u.p.quad==q
    # Target a genuinely narrow width on all platform fonts, not the Windows breakpoint.
    for width,expected in [(1320,True),(730,False)]:
        u.resize(width,720)
        for i in range(3):app.processEvents()
        assert b.wide==expected,(u.width(),b.width(),b.wide)
        assert all(b.rect().contains(x.mapTo(b,QPoint())) and b.rect().contains(x.mapTo(b,QPoint(x.width()-1,x.height()-1))) for x in buttons)
        assert u.timeline.width()>=120
    print('Transport: 9 visible icons, 34px, wide and compact layouts, mute and both loops, arrows routed to mapping, both Space gestures: OK.')
finally:u.close();app.processEvents()
