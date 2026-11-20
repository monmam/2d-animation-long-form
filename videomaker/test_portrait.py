import json
import tempfile
import unittest
from pathlib import Path

from make import output_size, reusable_shot
from validate import validate


class PortraitTests(unittest.TestCase):
    def test_legacy_projects_keep_landscape_dimensions(self):
        self.assertEqual(output_size({}), (1920, 1080))
        self.assertEqual(output_size({"aspect": "portrait"}), (1080, 1920))

    def test_resume_does_not_mix_portrait_and_landscape_shots(self):
        with tempfile.TemporaryDirectory() as directory:
            shot = Path(directory) / "shot_00.mp4"
            shot.touch()
            self.assertTrue(reusable_shot(str(shot), (1920, 1080)))
            self.assertFalse(reusable_shot(str(shot), (1080, 1920)))
            Path(str(shot) + ".size.json").write_text(json.dumps([1080, 1920]))
            self.assertTrue(reusable_shot(str(shot), (1080, 1920)))
            self.assertFalse(reusable_shot(str(shot), (1920, 1080)))

    def test_unsupported_aspect_is_rejected(self):
        project = {"aspect": "square", "shots": [{"kind": "card", "lines": [
            {"who": "narrator", "text": "A story."}
        ]}]}
        self.assertIn("aspect must be landscape or portrait", validate(project)["errors"])


if __name__ == "__main__":
    unittest.main()
