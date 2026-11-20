"""Short caption groups derived from narration and optional word timestamps."""
import re


def caption_groups(text, duration, word_times=None):
    words = text.split()
    if not words or duration <= 0:
        return []
    if word_times is None:
        weights = [max(2, len(re.sub(r"[^A-Za-z0-9]", "", word))) for word in words]
        total = sum(weights)
        elapsed = 0
        word_times = []
        for weight in weights:
            start = duration * elapsed / total
            elapsed += weight
            word_times.append((start, duration * elapsed / total))
    groups = []
    first = 0
    for index, word in enumerate(words):
        if index - first == 2 or re.search(r"[,.;:!?]$", word) or index == len(words) - 1:
            groups.append((" ".join(words[first:index + 1]), word_times[first][0], word_times[index][1]))
            first = index + 1
    return groups


def caption_at(cues, lines, time):
    for index, (_, _, text, start, end) in enumerate(cues):
        if start <= time < end:
            groups = caption_groups(text, end - start, lines[index].get("word_times"))
            return next((text for text, begin, finish in groups if begin <= time - start < finish), "")
    return ""
