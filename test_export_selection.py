
import unittest
from dataclasses import replace
from warp_export_settings import *

class SelectionTest(unittest.TestCase):
 def test_reset(self):
  p, standard=preset(SAFE_HD)
  assert output_size(p,(4096,2160))==(1920,1080)
  e=change(p,resolution='custom',width=1920,height=1200)
  self.assertEqual(e.name,CUSTOM)
  self.assertEqual(e.profile,p.profile)
  self.assertEqual(output_size(e,(4096,2160)),(1920,1200))
  self.assertEqual(preset(SAFE_HD),(p,standard))
 def test_fit(self):
  self.assertEqual(centered_viewport((1920,1080),(1920,1200)),(0,60,1920,1080))
 def test_projector(self):
  a=ExportSelection(resolution='projector')
  self.assertEqual(output_size(a,(1280,720),(4096,2160)),(4096,2160))
  with self.assertRaises(ValueError):output_size(a,(1280,720))
 def test_presets(self):
  for key,wh in [(SAFE_HD,(1920,1080)),(SAFE_UHD,(3840,2160))]:
   q,r=preset(key);self.assertEqual(output_size(q,(1920,1200)),wh)
   self.assertEqual((r['bitrate_mode'],r['bitrate'],r['audio_bitrate'],q.sample_rate,q.channels),('CBR',20,256,48000,2))
  with self.assertRaises(ValueError):output_size(ExportSelection(resolution='custom',width=1351),(1920,1080))
if __name__=='__main__':unittest.main()

