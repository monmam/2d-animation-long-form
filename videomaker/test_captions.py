import unittest

from captions import caption_at, caption_groups
from validate import validate


class CaptionTests(unittest.TestCase):
    def test_groups_preserve_words_and_break_at_punctuation(self):
        text = "One small gap, then the rails expand."
        groups = caption_groups(text, 4)
        self.assertEqual(" ".join(group[0] for group in groups), text)
        self.assertTrue(all(len(group[0].split()) <= 3 for group in groups))
        self.assertEqual(groups[0][0], "One small gap,")
        self.assertEqual(groups[-1][2], 4)

    def test_explicit_timestamps_preserve_pauses_and_hide_outside_speech(self):
        lines = [{"text": "A gap.", "word_times": [[0, .2], [1, 1.5]]}]
        cues = [("key", "narrator", "A gap.", 2, 4)]
        self.assertEqual(caption_at(cues, lines, 1), "")
        self.assertEqual(caption_at(cues, lines, 2.1), "A gap.")
        self.assertEqual(caption_at(cues, lines, 4), "")

    def test_bad_word_timestamps_are_rejected(self):
        project = {"shots": [{"kind": "card", "lines": [
            {"who": "narrator", "text": "Two words.", "word_times": [[0, 1]]}
        ]}]}
        self.assertTrue(any("word_times" in error for error in validate(project)["errors"]))


if __name__ == "__main__":
    unittest.main()
