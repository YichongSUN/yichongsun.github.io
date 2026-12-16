"""An 80-column dipole, drawn on a 2x4 subpixel grid in each Braille cell."""

import math

ESC = '\x1b['
RESET = ESC + '0m'
WIDTH, HEIGHT = 76, 10
# Each row is a bit mask, upper half first. The two extra rows hold the descender.
GLYPHS = {
    'Y': (8, [195, 195, 102, 102, 60, 24, 24, 24, 24, 24]),
    'i': (2, [3, 3, 0, 3, 3, 3, 3, 3, 3, 3]),
    'c': (6, [0, 0, 0, 30, 51, 48, 48, 48, 51, 30]),
    'h': (6, [48, 48, 48, 62, 51, 51, 51, 51, 51, 51]),
    'o': (6, [0, 0, 0, 30, 51, 51, 51, 51, 51, 30]),
    'n': (6, [0, 0, 0, 62, 51, 51, 51, 51, 51, 51]),
    'g': (6, [0, 0, 0, 31, 51, 51, 51, 51, 51, 31, 3, 30]),
    ' ': (3, []),
    'S': (7, [62, 99, 96, 96, 60, 6, 3, 3, 99, 62]),
    'U': (7, [99, 99, 99, 99, 99, 99, 99, 99, 99, 62]),
    'N': (7, [99, 99, 115, 115, 123, 111, 103, 103, 99, 99]),
}
INK = ['44;96;152', '55;135;192', '68;187;219', '108;231;239', '195;249;255']


def mark(name):
    glyphs = [GLYPHS.get(ch) for ch in name.split(' (')[0]]
    if not all(glyphs) or sum(w + 1 for w, _ in glyphs) - 1 > WIDTH:
        return {}
    start = (WIDTH - sum(w + 1 for w, _ in glyphs) + 1) // 2
    cells = {}
    for width, rows in glyphs:
        for y in range(0, len(rows), 2):
            for x in range(width):
                mask = 1 << (width - x - 1)
                ch = ' ▀▄█'[int(bool(rows[y] & mask)) + 2 * bool(rows[y + 1] & mask)]
                if ch != ' ':
                    cells[start + x, 2 + y // 2] = ch
        start += width + 1
    return cells


def pigment(rgb):
    return ESC + '38;2;' + rgb + 'm'


def field(t):
    """Sample five mirrored flux lines. Bright crests travel from pole to pole."""
    dots = {}

    def plot(x, y, color):
        x, y = round(x + WIDTH - 0.5), round(y + 2 * HEIGHT - 0.5)
        if 0 <= x < WIDTH * 2 and 0 <= y < HEIGHT * 4:
            cell = (x // 2, y // 4)
            bits, level = dots.get(cell, (0, 0))
            bit = ((1, 2, 4, 64), (8, 16, 32, 128))[x % 2][y % 4]
            dots[cell] = (bits | bit, max(level, color))

    p = max(0, min(1, (t - 0.42) / 0.57))
    squeeze = p * p * (3 - 2 * p)
    for j in range(5):
        count = 110 + 40 * j
        for k in range(count):
            u = k / (count - 1)
            phase = (u * 3 - 2.2 * t + j * 0.27) % 1
            if min(u, 1 - u) > t * 2.1 + 0.08 * math.sin(j * 18 + k * 5):
                continue
            if phase > t * 1.7 + 0.28 and k % 5:
                continue
            a = math.pi * u
            x = 21 * math.cos(a) + (6 + j * 10.8) * math.sin(2 * a)
            x *= 1 - 0.23 * squeeze
            if abs(x) < squeeze * 78:
                continue
            y = (4 + j * 3.65) * math.sin(a) ** (1.3 + 0.4 * j) * (1 - squeeze)
            color = 4 if phase < 0.05 else 2 if phase < 0.13 else (j + 1) % 2
            plot(x, y, color)
            plot(x, -y, color)
    if t < 0.49:
        for x in range(-22, 23):
            for y in [-1.5, -0.5, 0.5, 1.5]:
                if abs(x) > 18 or abs(y) == 1.5:
                    plot(x, y, 3 if x <= -18 else 2 if x >= 18 else 0)
    return {p: (chr(0x2800 + bits), INK[c]) for p, (bits, c) in dots.items()}


CYAN = ['118;235;239', '100;219;232', '82;198;227', '74;176;221', '79;153;218', '94;142;217']
BLUE = ['159;196;255', '141;185;255', '126;170;249', '116;155;242', '107;142;235', '102;133;226']


def frame(letters, t):
    cells = field(t) if t < 0.95 else {}
    for (x, y), ch in letters.items():
        age = t - (0.49 + 0.41 * abs(x - 37.5) / 37)
        if age >= 0:
            color = (CYAN if x < 51 else BLUE)[y - 2]
            cells[x, y] = (ch, '192;250;255' if age < 0.07 else color)
    return cells


def segment(cells, row, left, right):
    rgb, result = None, ''
    for x in range(left, right + 1):
        char, ink = cells.get((x, row), (' ', None))
        if ink and ink != rgb:
            result += pigment(ink)
            rgb = ink
        result += char
    return result + (RESET if rgb else '')


def patch(old, new):
    """Only touch changed spans inside the rows reserved by the first frame.

    End every update with LF so a line-buffered curl flushes it to a TTY.
    Cursor-up counts are relative to the blank line below the picture.
    """
    changes = {}
    for x, y in old.keys() | new.keys():
        if old.get((x, y)) != new.get((x, y)):
            changes.setdefault(y, []).append(x)
    cursor, output = HEIGHT, ''
    for y, xs in sorted(changes.items()):
        if y != cursor:
            output += ESC + str(abs(cursor - y)) + ('A' if cursor > y else 'B')
        cursor = y
        left, right = min(xs), max(xs)
        output += ESC + str(left + 3) + 'G' + segment(new, y, left, right)
    if cursor < HEIGHT - 1:
        output += ESC + str(HEIGHT - 1 - cursor) + 'B'
    return output + '\r\n' if changes else ''


def opening(name, byline, sentence):
    """Return the static header and a timeline of [milliseconds, bytes as text]."""
    letters = mark(name)
    if not letters:
        return byline + '\r\n\r\n' + sentence + '\r\n', []
    frames, previous = [], {}
    for ms in range(0, 1001, 40):
        cells = frame(letters, ms / 1000)
        delta = patch(previous, cells)
        if delta:
            frames.append([ms, ('\r\n' * HEIGHT if ms == 0 else '') + delta])
        previous = cells
    # Flush every reveal. The last redraw also keeps the full sentence searchable.
    frames[-1][1] += byline + '\r\n\r\n'
    first, *rest = sentence.split('\r\n')
    words = first.split()
    indent = first[: len(first) - len(first.lstrip())]
    for i in range(0, len(words), 2):
        prefix = ESC + '1A' if i else ''
        shown = indent + ' '.join(words[: i + 2])
        frames.append([1040 + int(240 * i / len(words)), prefix + shown + '\r\n'])
    for line in rest:
        frames[-1][1] += line + '\r\n'
    rows = ['  ' + segment(previous, y, 0, WIDTH - 1) for y in range(HEIGHT)]
    return '\r\n'.join([r.rstrip() for r in rows] + [byline, '', sentence, '']), frames
