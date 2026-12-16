"""Build the public representations directly from the Simple page."""

import json
import re
import textwrap
import unicodedata
from html.parser import HTMLParser
from itertools import chain
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from xml.etree.ElementTree import TreeBuilder

from opening import RESET, opening, pigment

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
BASE = 'https://' + (ROOT / 'CNAME').read_text().strip() + '/'
SOURCE = urljoin(BASE, 'simple.html')
BOLD = '\033[1m'
CYAN = pigment('110;216;226')
BLUE = pigment('137;183;245')
MUTED = pigment('151;169;193')
RULE = pigment('65;88;115')
CRLF = '\r\n'
BLOCK = re.compile('[▀-▟]')


class SimplePage(HTMLParser):
    """The page has explicit closing tags except for HTML void elements."""

    void = frozenset(
        [
            'area',
            'base',
            'br',
            'col',
            'embed',
            'hr',
            'img',
            'input',
            'link',
            'meta',
            'param',
            'source',
            'track',
            'wbr',
        ]
    )

    def __init__(self, html):
        super().__init__()
        self.tree = TreeBuilder()
        self.feed(html)
        self.close()
        self.root = self.tree.close()

    def handle_starttag(self, tag, attrs):
        self.tree.start(tag, dict(attrs))
        if tag in self.void:
            self.tree.end(tag)

    def handle_endtag(self, tag):
        self.tree.end(tag)

    def handle_data(self, data):
        self.tree.data(data)


def sanitise(value):
    # Collapse HTML whitespace and disallow C0/C1, bidi overrides and other controls.
    return ''.join(' ' if unicodedata.category(ch).startswith('C') else ch for ch in value)


def clean(value):
    return ' '.join(sanitise(value).split())


def text(node):
    return clean(''.join(node.itertext()))


def safe_url(value):
    if not value or clean(value) != value or any(ch in value for ch in ' <>\\'):
        raise ValueError(f'Unsafe URL: {value!r}')
    url = urljoin(SOURCE, value)
    parts = urlsplit(url)
    if not ((parts.scheme == 'https' and parts.hostname) or (parts.scheme == 'mailto' and parts.path)):
        raise ValueError(f'Unsupported URL: {value!r}')
    return url


def links(node):
    return [{'label': text(a), 'url': safe_url(a.get('href'))} for a in node.iter('a')]


def osc(label, url):
    return f'\033]8;;{url}\033\\{label}\033]8;;\033\\'


def linked(label, url):
    return osc(BLUE + label + RESET, url)


def md(label, url):
    return '[' + label.replace(']', r'\]') + '](<' + url + '>)'


def prose(node, form):
    # Keep links attached to their original text even if labels repeat.
    def visit(element):
        if element.tag == 'a':
            return form(text(element), safe_url(element.get('href')))
        return sanitise(element.text or '') + ''.join(
            visit(child) + sanitise(child.tail or '') for child in element
        )

    return ' '.join(visit(node).split())


def linked_words(label, url):
    # Each word stays clickable even if a link spans two terminal rows.
    return ' '.join(linked(word, url) for word in label.split())


def paper(item):
    (title,) = links(item)
    venue = text(item.find(".//span[@class='venue']"))
    result = {'title': title['label'], 'venue': venue, 'url': title['url']}
    match = re.fullmatch(r'(.+), (\d{4})(?: · (.+))?', venue)
    if match:
        result['venue'] = match[1]
        result['year'] = int(match[2])
        if match[3]:
            result['credit'] = match[3]
    return result


def citation(entry):
    value = entry['venue']
    if 'year' in entry:
        value += ', ' + str(entry['year'])
    if 'credit' in entry:
        value += ' · ' + entry['credit']
    return value


def columns(line):
    return sum(2 if unicodedata.east_asian_width(c) in 'WF' else 1 for c in line)


def type_line(line, step):
    """Flush at word boundaries and resume at the next column on the same row."""
    start = column = 0
    next_cut = step
    prefix = style = ''
    in_link = False
    for match in re.finditer(r'\033\]8;;[^\033]*\033\\|\033\[[\d;]*m| +|[^ \033]+', line):
        token = match.group()
        if token.startswith('\033]'):
            in_link = token != '\033]8;;\033\\'
        elif token.startswith('\033['):
            style = '' if token == RESET else token
        elif BLOCK.match(token) or token[0] == '─' or (column and token.startswith('    ')):
            break  # Keep the portrait and rules intact.
        else:
            column += columns(token)
            if token == ' ' and not in_link and column >= next_cut:
                # A newline flushes line-buffered curl. Always leave the cursor
                # below the text with normal styling, even if the user cancels.
                yield prefix + line[start:match.end()] + (RESET if style else '') + CRLF
                start = match.end()
                prefix = f'\033[1A\033[{column + 1}G' + style
                next_cut = column + step
    yield prefix + line[start:] + CRLF


def body_frames(readme, papers, contacts):
    """Use short groups for prose and slightly longer ones for citations."""
    elapsed = 0
    frames = []
    drawing = False
    for block, step in ((readme, 9), (papers, 16), (contacts, 14)):
        for line in block.splitlines():
            has_blocks = bool(BLOCK.search(line))
            if drawing and not has_blocks:
                elapsed += 720  # Let the complete portrait sit before it scrolls.
            drawing = has_blocks
            for chunk in type_line(line, step):
                frames.append([elapsed, chunk])
                elapsed += 32
            elapsed += 12 if line else 48
    return frames


def center(value):
    return ' ' * max(0, (80 - columns(value)) // 2) + value


def section(label):
    return ['  ' + BOLD + CYAN + label + RESET + '  ' + RULE + '─' * (74 - columns(label)) + RESET, '']


def portrait_rows(portrait):
    """Each block uses two ANSI colours. An empty half keeps the terminal background."""
    from PIL import Image

    local = (ROOT / urlsplit(portrait['url']).path.lstrip('/')).resolve()
    if not local.is_relative_to(ROOT / 'assets') or not local.is_file():
        raise ValueError('Expected a local portrait under assets/')
    sprite = HERE / (local.stem + '.json')
    if sprite.is_file():
        cells = json.loads(sprite.read_text(encoding='utf-8'))
    else:
        with Image.open(local) as source:
            pixels = source.convert('RGB').resize((22, 30), Image.Resampling.LANCZOS)
            pixels = pixels.point(lambda c: (c // 16) * 16 + 8)
        cells = [
            [('▀', pixels.getpixel((x, y)), pixels.getpixel((x, y + 1))) for x in range(pixels.width)]
            for y in range(0, pixels.height, 2)
        ]
    rows = []
    for row in cells:
        line, last = '', None
        for char, fg, bg in row:
            if not re.fullmatch('[ ▀-▟]', char):
                raise ValueError('Expected a block character or a space')
            style = RESET
            if fg:
                background = '48;2;{:d};{:d};{:d}'.format(*bg) if bg else '49'
                style = '\033[38;2;{:d};{:d};{:d};{}m'.format(*fg, background)
            if style != last:
                line += style
                last = style
            line += char
        rows.append(line + RESET)
    return rows, len(cells[0])


def biography(paragraphs, portrait, title):
    picture, picture_width = portrait_rows(portrait)
    picture_start = 78 - picture_width
    gap = 7
    lines = section(title)
    row = 0
    for paragraph in paragraphs:
        note = 'note' in paragraph.get('class', '').split()
        words = text(paragraph).split()
        styled = prose(paragraph, linked_words).split()
        start = 0
        while start < len(words):
            width = (picture_start - 2 - gap if row < len(picture) else 76) - (2 if note else 0)
            end = start + 1
            while end < len(words) and columns(' '.join(words[start : end + 1])) <= width:
                end += 1
            first = ' '.join(words[start:end])
            line = ' '.join(styled[start:end])
            start = end
            if note:
                line = CYAN + '│ ' + RESET + line
            if row < len(picture):
                line += ' ' * (width - columns(first) + gap) + picture[row]
            lines.append('  ' + line)
            row += 1
        lines.append(' ' * picture_start + picture[row] if row < len(picture) else '')
        row += 1
    lines.extend(' ' * picture_start + part for part in picture[row:])
    return lines


def terminal_papers(papers, closing, title):
    lines = section(title)
    for n, item in enumerate(papers, 1):
        for i, line in enumerate(textwrap.wrap(item['title'], 71, break_on_hyphens=False)):
            number = linked(f'{n:02}', item['url']) if i == 0 else '  '
            lines.append('  ' + number + '   ' + BOLD + line + RESET)
        lines.extend('       ' + MUTED + line + RESET for line in textwrap.wrap(citation(item), 71))
        lines.append('')
    return lines + ['  ' + prose(closing, linked), '']


def build(html):
    page = SimplePage(html).root
    main = page.find('body/main')
    name = text(page.find(".//a[@class='site-title']"))
    readme = text(main.find('h1'))
    opening_line, *paragraphs = main.findall(".//section[@data-view='readme']/p")
    papers = main.find(".//section[@data-view='papers']")
    selected = 'SELECTED ' + text(page.find(".//a[@href='#papers']")).upper()
    publications = [paper(item) for item in papers.findall('ul/li')]
    closing = papers.find('p')
    sidebar = main.find('aside')
    photo = sidebar.find('figure/img')
    portrait = {'alt': clean(photo.get('alt')), 'url': safe_url(photo.get('src'))}
    contacts = links(sidebar)
    elsewhere = text(sidebar.find('p'))
    footer = text(page.find('body/footer/p'))
    sentence = text(opening_line)
    if not all([name, sentence, paragraphs, publications, contacts]):
        raise ValueError('Missing required Simple page content')

    profile = {
        'name': name,
        'source': SOURCE,
        'opening': sentence,
        'readme': [text(p) for p in paragraphs if 'note' not in p.get('class', '').split()],
        'portrait': portrait,
        'links': contacts.copy(),
    }
    notes = [text(p) for p in paragraphs if 'note' in p.get('class', '').split()]
    if notes:
        profile['recruitment'] = '\n\n'.join(notes)
    seen = {item['url'] for item in contacts + publications}
    for item in links(main):
        if item['url'] not in seen:
            profile['links'].append(item)
            seen.add(item['url'])

    heading = center(name).replace(name, osc(BOLD + CYAN + name + RESET, portrait['url']))
    intro = CRLF.join(center(s) for s in textwrap.wrap(sentence, 76, break_on_hyphens=False))
    header, frames = opening(name, heading, intro)
    contact_lines = [
        '  ' + MUTED + elsewhere + RESET,
        '',
        '  ' + ('  ' + RULE + '·' + RESET + '  ').join(linked(**item) for item in contacts),
        '',
        '  ' + RULE + '─' * 76 + RESET,
        '  ' + osc(MUTED + footer + RESET, SOURCE),
        '',
    ]

    def document(markdown):
        link = md if markdown else lambda label, url: f'{label} <{url}>'
        h = '## ' if markdown else ''
        intro = [(('# ' if markdown else '') + name), ('> ' if markdown else '') + sentence]
        about = [h + readme, *(prose(p, link) for p in paragraphs)]
        entries = [h + selected]
        for i, entry in enumerate(publications, 1):
            title = link(entry['title'], entry['url'])
            entries.append(f'{i}. {title}  \n   {citation(entry)}')
        entries.append(prose(closing, link))
        end = [
            ('!' if markdown else '') + link(portrait['alt'], portrait['url']),
            elsewhere,
            '\n'.join('- ' + link(**item) for item in contacts),
            footer,
        ]
        return intro, about, entries, end

    intro, about, entries, end = document(False)
    readme_text = CRLF.join([''] + biography(paragraphs, portrait, readme) + [''])
    papers_text = CRLF.join([''] + terminal_papers(publications, closing, selected) + [''])
    contacts_text = CRLF.join(contact_lines)
    return {
        'profile': profile,
        'publications': publications,
        'frames': frames,
        'bodyFrames': body_frames(readme_text, papers_text, contacts_text),
        'header': header,
        'readme': readme_text,
        'papers': papers_text,
        'contacts': contacts_text,
        'markdown': '\n\n'.join(chain.from_iterable(document(True))) + '\n',
        'plainHeader': '\n\n'.join(intro) + '\n',
        'plainReadme': '\n\n'.join(intro + about + end) + '\n',
        'plainPapers': '\n\n'.join(entries) + '\n',
        'plain': '\n\n'.join(intro + about + entries + end) + '\n',
    }


if __name__ == '__main__':
    site = build((ROOT / 'simple.html').read_text(encoding='utf-8'))
    (HERE / 'generated.json').write_text(json.dumps(site, ensure_ascii=False), encoding='utf-8')
    size = sum(len(data.encode()) for _, data in site['frames'])
    print(f'{len(site["publications"])} papers, {len(site["frames"])} frames, {size} intro bytes')
