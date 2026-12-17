import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent/'.deps'))

from PySide6.QtGui import QColor,QImage,QGuiApplication
from warp_core import Project,Warp
from warp_v1_calibration import load_calibration, save_calibration, apply_calibration, duplicate_calibration
from warp_v1_color import DEFAULT_COLOR, apply_color,validate_color
from warp_v1_patterns import PATTERNS,pattern_image

class Assets(unittest.TestCase):
    def test_patterns(self):
        app=QGuiApplication.instance() or QGuiApplication([])
        for kind in PATTERNS:
            result=pattern_image(160,96,kind)
            self.assertEqual((result.width(),result.height()),(160,96))
            colors={result.pixel(x,y) for x in range(160) for y in range(96)}
            self.assertEqual(len(colors)==1,kind in ('Fond noir','Fond blanc'))
        self.assertNotEqual(pattern_image(160,96,'Grille','#f11d00',1,12),pattern_image(160,96,'Grille','#ffffff',3,20))
        red=pattern_image(160,96,'Grille','#f11d00',1,12)
        red.fill(QColor('green'))
        self.assertEqual(pattern_image(160,96,'Grille','#f11d00',1,12).pixelColor(80,48),QColor('#f11d00'))

    def test_color(self):
        image=QImage(15,9,QImage.Format.Format_RGBA8888)
        image.fill(QColor(160,80,40,123))
        self.assertIs(apply_color(image,DEFAULT_COLOR),image)
        for key in DEFAULT_COLOR:
            result=apply_color(image,{key:40})
            self.assertNotEqual(result.pixelColor(4,4).getRgb()[:3],(160,80,40))
            self.assertEqual(result.pixelColor(4,4).alpha(),123)
        gray=apply_color(image,{'saturation':-100}).pixelColor(0,0).getRgb()
        self.assertEqual(gray[0],gray[1])
        self.assertEqual(gray[1],gray[2])
        result=apply_color(image,dict.fromkeys(DEFAULT_COLOR,25))
        self.assertEqual(result.pixelColor(0,0).alpha(),123)
        self.assertEqual(image.pixelColor(4,4).getRgb(),(160,80,40,123))
        with self.assertRaises(ValueError): validate_color({'gamma':float('nan')})

    def test_shared_renderer_color(self):
        image=pattern_image(160,96,'Barres de couleurs')
        p=Project(width=160,height=96,mesh_on=True,masks_on=True)
        p.mesh_points[4]=[0.53,0.46]
        p.masks=[{'points':[[0.1,0.2],[0.2,0.2],[0.2,0.4],[0.1,0.4]],'feather':0}]
        p.color={'temperature':45,'saturation':-32,'gamma':30}
        warp=Warp(p,160,96)
        preview=warp.raster_image(image,160,96)
        exported=QImage(160,96,QImage.Format.Format_RGB32)
        warp.frame(exported,image)
        self.assertEqual(preview.convertToFormat(exported.format()),exported)
        self.assertEqual(exported.pixelColor(24,28).getRgb()[:3],(0,0,0))
        without=QImage(160,96,QImage.Format.Format_RGB32)
        p.color=DEFAULT_COLOR.copy()
        Warp(p,160,96).frame(without,image)
        self.assertNotEqual(exported,without)

    def test_portable_calibration(self):
        p=Project(media='Y:/secret.mov',width=1920,height=1200)
        p.mesh_on=True
        p.masks_on=True
        p.masks=[{'points':[[0.1,0.2],[0.2,0.2],[0.2,0.4],[0.1,0.4]],'feather':3}]
        if hasattr(p,'color'): p.color={'gamma':25}
        if hasattr(p,'flip_x'): p.flip_x=True
        if hasattr(p,'point_locks'): p.point_locks={'Mesh':[4],'Mask:0':[2]}
        with tempfile.TemporaryDirectory() as td:
            a=Path(td)/'a.warpcal.json'
            b=Path(td)/'b.warpcal.json'
            save_calibration(a,'Meyrin été',p)
            with self.assertRaises(FileExistsError): save_calibration(a,'Ne rien écraser',p)
            self.assertNotIn('secret',a.read_text(encoding='utf-8'))
            self.assertNotIn('export',a.read_text(encoding='utf-8'))
            name,data=load_calibration(a)
            self.assertEqual(name,'Meyrin été')
            from_media=Project(media='new.webm',bitrate=35)
            new=apply_calibration(from_media,data)
            self.assertEqual(new.media,'new.webm')
            self.assertEqual(new.bitrate,35)
            self.assertEqual(new.height,1200)
            self.assertTrue(new.mesh_on)
            self.assertEqual(new.masks,p.masks)
            if hasattr(p,'color'): self.assertEqual(new.color['gamma'],25)
            if hasattr(p,'flip_x'): self.assertTrue(new.flip_x)
            if hasattr(p,'point_locks'): self.assertEqual(new.point_locks,p.point_locks)
            duplicate_calibration(a,b,'Autre salle')
            self.assertEqual(load_calibration(b),('Autre salle',data))
            b.write_text(a.read_text(encoding='utf-8').replace('"width":','"width": 640, "width":'),encoding='utf-8')
            with self.assertRaises(ValueError): load_calibration(b)

if __name__=='__main__':
    unittest.main()
