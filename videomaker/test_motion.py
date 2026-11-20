import unittest

from kit import motion_pose, begin_prop
from validate import validate_motion


class MotionTests(unittest.TestCase):
    def test_motion_holds_before_and_after_its_scheduled_action(self):
        track = {"start": 1, "duration": 2, "from": [0, 0, 0, 1], "to": [100, 50, 90, 2]}
        self.assertEqual(motion_pose(track, 0), (0, 0, 0, 1))
        self.assertEqual(motion_pose(track, 2), (50, 25, 45, 1.5))
        self.assertEqual(motion_pose(track, 4), (100, 50, 90, 2))

    def test_invalid_track_cannot_reach_renderer(self):
        for duration in (0, -1, float("nan"), True):
            shot = {"camera_path": {"duration": duration, "from": [960, 540, 1], "to": [1200, 620, 2]}}
            self.assertTrue(validate_motion(shot, "shot"))
        self.assertTrue(validate_motion({"prop_motion": {"ball": {"duration": 1, "from": [0, 0], "to": [0, 1]}}}, "shot"))

    def test_absent_track_still_saves_canvas_for_matching_restore(self):
        from unittest.mock import Mock

        canvas = Mock()
        begin_prop(canvas, {}, "ball", 0, 100, 200)
        canvas.save.assert_called_once_with()
        canvas.translate.assert_not_called()


if __name__ == "__main__":
    unittest.main()
