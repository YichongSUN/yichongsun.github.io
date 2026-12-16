"""Encode the original pixel portrait as foreground/background block cells."""

import json
import sys
from itertools import pairwise

from PIL import Image

# Boundaries in the 1254 px artwork. Align the rims, catchlights and chin mark
# to cell edges so averaging across a whole character cannot erase them.
X = (162, 192, 221, 250, 280, 310, 339, 366, 393, 412, 432, 468, 508, 527, 543, 572, 600, 628,
     664, 686, 710, 739, 759, 777, 811, 831, 851, 884, 914, 945, 977, 1007, 1034, 1060, 1086, 1113)
Y = (75, 134, 193, 251, 310, 369, 428, 486, 545, 604, 665, 706, 744, 794, 850, 919, 979, 1048, 1105, 1155, 1202)


def masks():
    """Map Unicode blocks to foreground samples on an 8 by 8 grid."""
    for vertical, blocks in enumerate(('▁▂▃▄▅▆▇', '▏▎▍▌▋▊▉')):
        for n, glyph in enumerate(blocks, 1):
            yield glyph, [i for i in range(64) if (i % 8 if vertical else 7 - i // 8) < n]
    for glyph, bits in [('▘', 1), ('▝', 2), ('▖', 4), ('▗', 8), ('▚', 9)]:
        yield glyph, [i for i in range(64) if bits & (1 << (2 * (i // 32) + i % 8 // 4))]


MASKS = list(masks())


def half(pixels):
    visible = [p[:3] for p in pixels if p[3] >= 128]
    if sum(p[3] for p in pixels) >= 4096:
        return [round(sum(channel) / len(visible)) for channel in zip(*visible)]


def tile(pixels):
    if any(p[3] < 128 for p in pixels):
        top, bottom = half(pixels[:32]), half(pixels[32:])
        if top:
            return '▀', top, bottom
        return ('▄' if bottom else ' '), bottom, None

    total = tuple(map(sum, zip(*pixels)))
    best = -1
    for glyph, indices in MASKS:
        n = len(indices)
        part = tuple(map(sum, zip(*(pixels[i] for i in indices))))
        # Maximising between-group variance minimises the squared colour error.
        score = sum((64 * part[c] - n * total[c]) ** 2 for c in range(3)) / (n * (64 - n))
        if score > best:
            best = score
            fg = [round(part[c] / n) for c in range(3)]
            bg = [round((total[c] - part[c]) / (64 - n)) for c in range(3)]
            chosen = glyph, fg, bg
    return chosen


def lift(rgb):
    """Keep the darkest hair visible on dark terminal backgrounds."""
    if rgb:
        strength = max(0, 1 - max(rgb) / 96)
        return [round(v + strength * delta) for v, delta in zip(rgb, (18, 22, 30))]


def encode(image):
    if image.size != (1254, 1254):
        raise ValueError('Expected the original 1254 by 1254 portrait')
    source = image.convert('RGBa')
    for top, bottom in pairwise(Y):
        row = []
        for left, right in pairwise(X):
            patch = source.resize((8, 8), Image.Resampling.BOX, box=(left, top, right, bottom))
            glyph, fg, bg = tile(patch.convert('RGBA').get_flattened_data())
            if top < 604 or left < 339 or left >= 977:
                fg, bg = lift(fg), lift(bg)
            row.append((glyph, fg, bg))
        yield json.dumps(row, separators=(',', ':'), ensure_ascii=False)


if __name__ == '__main__':
    with Image.open(sys.argv[1]) as original:
        print('[\n' + ',\n'.join(encode(original)) + '\n]')
