
import unittest
import math
from warp_mask_edit import *
A=[[0,0],[100,0],[100,50],[0,50]]
B=[[50,25],[150,25],[150,75],[50,75]]
class MaskEditTest(unittest.TestCase):
 def test_select_top_and_vertex(self):
  self.assertEqual(hit([A,B],0,(75,35)),(1,'move',None))
  self.assertEqual(hit([A,B],0,(100,50)),(0,'vertex',2))
  self.assertEqual(hit([A,B],None,(180,100)),None)
 def test_transform_handles(self):
  for key,point in handles(A).items():self.assertEqual(hit([A],0,point),(0,key,None))
 def test_drag_outside_and_rotate(self):
  self.assertEqual(transform(A,'move',(50,25),(-10,22))[0],[-60,-3])
  rotated=transform(A,'rotate',(100,25),(50,75))
  self.assertAlmostEqual(rotated[0][0],75)
  self.assertAlmostEqual(rotated[0][1],-25)
 def test_vertex_scale(self):
  self.assertEqual(transform(A,'vertex',(0,0),(-2,3),0)[0],[-2,3])
  self.assertEqual(transform(A,'scale',(100,25),(150,25)),[[-50,-25],[150,-25],[150,75],[-50,75]])
if __name__=='__main__':unittest.main()

