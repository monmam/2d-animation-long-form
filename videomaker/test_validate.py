import unittest

from validate import validate


def project_with_scene_sets(names, words):
    base, extra = divmod(words, len(names))
    shots = []
    for i, name in enumerate(names):
        count = base + (1 if i < extra else 0)
        shots.append({"kind": "scene", "set": name, "lines": [{"who": "narrator", "text": "story " * count}]})
    return {"shots": shots, "narrator": "narrator"}


class SceneSetCountTests(unittest.TestCase):
    def test_short_project_requires_four_custom_scene_backgrounds(self):
        result = validate(project_with_scene_sets(["london_admin_office_1995"], 200), "short", {"london_admin_office_1995"})
        self.assertIn("need at least 4 distinct custom scene backgrounds for short; found 1", result["errors"])

    def test_short_project_with_four_custom_scene_backgrounds_passes_scene_count(self):
        names = ["office_1", "office_2", "bank_3", "court_4"]
        result = validate(project_with_scene_sets(names, 200), "short", set(names))
        self.assertFalse(any("distinct custom scene backgrounds" in e for e in result["errors"]))

    def test_builtin_sets_do_not_count_as_generated_custom_backgrounds(self):
        result = validate(project_with_scene_sets(["office", "sky", "one_custom"], 200), "short", {"one_custom"})
        self.assertIn("need at least 4 distinct custom scene backgrounds for short; found 1", result["errors"])

    def test_long_project_requires_six_custom_scene_backgrounds(self):
        names = [f"location_{i}" for i in range(5)]
        result = validate(project_with_scene_sets(names, 1050), "long", set(names))
        self.assertIn("need at least 6 distinct custom scene backgrounds for long; found 5", result["errors"])


if __name__ == "__main__":
    unittest.main()
