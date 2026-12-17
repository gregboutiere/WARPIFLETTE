from dataclasses import dataclass, field
import copy
import unittest
from PySide6.QtCore import QPointF, QRectF
from warp_v1_precision import PrecisionControls, reflect_order, update_point_locks, validate_point_locks
from warp_core import valid_quad
from warp_geometry import identity, validate_mesh


@dataclass
class Fixture:
    width: int=1920
    height: int=1080
    quad: list=field(default_factory=lambda:[[.1,.2],[.8,.12],[.92,.8],[.16,.9]])
    mesh_n: int=3
    mesh_points: list=field(default_factory=lambda:identity(3))
    mesh_offset: list=field(default_factory=lambda:[.05,-.08])
    masks: list=field(default_factory=lambda:[{'points':[[.2,.25],[.5,.25],[.5,.55],[.2,.55]]}])
    point_locks: dict=field(default_factory=dict)
    flip_x: bool=False
    flip_y: bool=False


class Harness(PrecisionControls):
    edit_mode='Quad';mask_index=0
    def __init__(self):
        self.p=Fixture();self.states=[];self.last_error=''
    def remember(self):self.states.append(copy.deepcopy(self.p))
    def sync(self):pass
    def tick(self):pass
    def statusBar(self):return self
    def showMessage(self,msg,_):self.last_error=msg
    def selected_geometry(self):return 0
    def mask_obj(self):return self.p.masks[0]
    def control_points(self):
        if self.edit_mode=='Masques':return self.mask_obj()['points']
        if self.edit_mode=='Mesh':return self.p.mesh_points
        return self.p.quad
    def display_points(self):
        offset=QPointF(*self.p.mesh_offset) if self.edit_mode=='Mesh' else QPointF()
        return [QPointF(*p)+offset for p in self.control_points()]


class PrecisionTests(unittest.TestCase):
    def setUp(self):self.h=Harness()

    def test_quad_alignment_with_locked_reference_and_undo(self):
        self.h.precision_toggle_lock(True)
        self.assertTrue(self.h.precision_align([0,1],1))
        self.assertEqual(self.h.p.quad[0][1],self.h.p.quad[1][1])
        self.assertEqual(self.h.p.quad[0],self.h.states[-1].quad[0])
        self.assertFalse(self.h.precision_transform('center'))
        self.assertIn('verrouill',self.h.last_error)
        self.h.p=self.h.states.pop()
        self.assertNotEqual(self.h.p.quad[0][1],self.h.p.quad[1][1])
        self.assertTrue(self.h.precision_lock(0))
        self.assertTrue(self.h.precision_guard(self.h.p.quad,kind='Quad'))

    def test_quad_flip_and_rotation_are_not_self_intersecting(self):
        original=copy.deepcopy(self.h.p.quad)
        self.assertTrue(self.h.precision_transform('flip_x'))
        self.assertTrue(self.h.p.flip_x)
        self.assertTrue(valid_quad(self.h.p.quad))
        validate_mesh(3,self.h.p.mesh_points)
        self.assertTrue(self.h.precision_transform('flip_x'))
        self.assertFalse(self.h.p.flip_x)
        for actual, expected in zip(self.h.p.quad,original):
            for a,b in zip(actual,expected):self.assertAlmostEqual(a,b)
        self.assertTrue(self.h.precision_transform('trs',20,90))
        self.assertTrue(valid_quad(self.h.p.quad))

    def test_rotation_uses_pixel_metric_and_mask_flip_leaves_project_color_orientation(self):
        self.h.edit_mode='Masques'
        self.assertTrue(self.h.precision_transform('center'))
        original=copy.deepcopy(self.h.control_points())
        self.assertTrue(self.h.precision_transform('trs',90,100))
        p=self.h.control_points()
        # The upper horizontal edge becomes a vertical edge of equal physical length.
        self.assertAlmostEqual((p[1][1]-p[0][1])*1080,(original[1][0]-original[0][0])*1920)
        self.assertTrue(self.h.precision_transform('flip_y'))
        self.assertFalse(self.h.p.flip_y)

    def test_structural_ids_and_snap(self):
        locks={'Mesh':[8], 'Mask:0':[0,2], 'Mask:1':[1], 'Quad':[3]}
        locks=update_point_locks(locks,'insert_vertex',2)
        self.assertEqual(locks['Mask:0'],[0,3])
        locks=update_point_locks(locks,'delete_vertex',0)
        self.assertEqual(locks['Mask:0'],[2])
        locks=update_point_locks(locks,'delete_mask',0)
        self.assertEqual(locks['Mask:0'],[1])
        locks=update_point_locks(locks,'reset_mesh',0)
        self.assertNotIn('Mesh',locks)
        self.h.p.point_locks=locks
        validate_point_locks(self.h.p)
        self.h.p.point_locks['Mask:0']=[4]
        with self.assertRaises(ValueError):validate_point_locks(self.h.p)
        class Snap:
            def isChecked(self):return True
            def area(self):return QRectF(0,0,500,500)
        self.h.preview=self.h.snap_btn=Snap()
        self.assertEqual(self.h.precision_snap(.99,.51),(1,.5))
        self.assertEqual(self.h.precision_snap(.97,.53),(.97,.53))
        self.assertEqual(reflect_order('Mesh',9,0),[2,1,0,5,4,3,8,7,6])


if __name__=='__main__':unittest.main()

