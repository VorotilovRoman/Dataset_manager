"""Pure original-pixel geometry, executable without Qt."""
import unittest

from frontend_2.app.ui.annotations.geometry import move, rectangle, valid


class GeometryTests(unittest.TestCase):
    def test_reverse_drag_clamped_to_original(self):
        g = rectangle((15, 20), (-2, 1.5), 12, 9)
        self.assertEqual(g, {"x": 0, "y": 1.5, "width": 12, "height": 7.5})
        self.assertTrue(valid(g, 12, 9))

    def test_move_preserves_extent(self):
        g = {"x": 2, "y": 2, "width": 3, "height": 4}
        self.assertEqual(move(g, 100, -100, 12, 9),
                         {"x": 9, "y": 0, "width": 3, "height": 4})

    def test_nonfinite_and_outside(self):
        for g in ({"x": 0, "y": 0, "width": float("nan"), "height": 1},
                  {"x": 11, "y": 0, "width": 2, "height": 1},
                  {"x": True, "y": 0, "width": 1, "height": 1}):
            self.assertFalse(valid(g, 12, 9))
