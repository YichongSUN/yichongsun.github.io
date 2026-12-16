"""Checks against the source page, including edits made only in memory."""

import json
import re
import unittest

from build import (
    ROOT,
    SimplePage,
    build,
    citation,
    clean,
    columns,
    links,
    safe_url,
    text,
)

HTML = (ROOT / 'simple.html').read_text(encoding='utf-8')
SGR = re.compile(r'\033\[[\d;]+m')
OSC = re.compile(r'\033\]8;;([^\033]*)\033\\')


def visible(value):
    return re.sub('[▀-▟│]', '', OSC.sub('', SGR.sub('', value)))


class BuildTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.page = SimplePage(HTML).root
        cls.site = build(HTML)
        cls.ansi = ''.join(cls.site[k] for k in ['header', 'readme', 'papers', 'contacts'])

    def test_source_text_and_order(self):
        about = self.page.findall(".//section[@data-view='readme']/p")
        profile = self.site['profile']
        intro = [profile['opening'], *profile['readme']]
        if 'recruitment' in profile:
            intro.extend(profile['recruitment'].split('\n\n'))
        self.assertEqual(intro, list(map(text, about)))
        items = self.page.findall(".//section[@data-view='papers']/ul/li")
        self.assertEqual(len(items), len(self.site['publications']))
        expected = [profile['name'], *intro]
        for node, paper in zip(items, self.site['publications']):
            self.assertEqual(links(node), [{'label': paper['title'], 'url': paper['url']}])
            self.assertEqual(citation(paper), text(node.find('span')))
            expected.extend([paper['title'], citation(paper)])
        for result in (visible(self.ansi), self.site['plain'], self.site['markdown']):
            normalized = clean(re.sub(r'\[([^\]]*)\]\(<[^>]+>\)| <[^>]+>', r'\1', result))
            pos = 0
            for phrase in expected:
                pos = normalized.index(phrase, pos) + len(phrase)

    def test_links_and_agent_formats(self):
        urls = {a['url'] for a in links(self.page.find('body/main'))}
        urls.add(safe_url(self.page.find('.//aside/figure/img').get('src')))
        self.assertLessEqual(urls, set(OSC.findall(self.ansi)))
        for key in ('markdown', 'plain', 'plainReadme', 'plainPapers', 'plainHeader'):
            self.assertNotRegex(self.site[key], r'[\x00-\x09\x0b-\x1f\x7f-\x9f]')
        for key in ('markdown', 'plain'):
            for url in urls:
                self.assertIn(url, self.site[key])
        self.assertTrue(self.site['markdown'].startswith('# ' + self.site['profile']['name']))

    def test_terminal_avatar(self):
        photo = self.page.find('.//aside/figure/img').get('src')
        self.assertEqual(self.site['profile']['portrait']['url'], safe_url(photo))
        rows = [SGR.sub('', OSC.sub('', row)) for row in self.site['readme'].splitlines()]
        picture = [row for row in rows if re.search('[▀-▟]', row)]
        self.assertTrue(picture)
        self.assertTrue(all(columns(row) == 78 for row in picture))
        if photo.endswith('profile1-web.jpg'):
            self.assertEqual(len(picture), 20)
            self.assertTrue(all(re.fullmatch('[ ▀-▟]{35}', row[-35:]) for row in picture))
            self.assertTrue(any('▄' in row for row in picture))
            self.assertIn(';49m', self.site['readme'])
        for key in ('plain', 'plainReadme', 'markdown'):
            self.assertNotRegex(self.site[key], '[▀-▟]')

    def test_body_reveal_reconstructs_static_rows(self):
        rows = []
        times = []
        for ms, chunk in self.site['bodyFrames']:
            times.append(ms)
            self.assertTrue(chunk.endswith('\r\n'))
            self.assertEqual(len(OSC.findall(chunk)) % 2, 0)
            clean_row = OSC.sub('', SGR.sub('', chunk[:-2]))
            continuation = re.match(r'\033\[1A\033\[(\d+)G', clean_row)
            if continuation:
                self.assertEqual(int(continuation[1]), columns(rows[-1]) + 1)
                rows[-1] += clean_row[continuation.end():]
            else:
                rows.append(clean_row)
            self.assertNotIn('\033', rows[-1])
        static = self.site['readme'] + self.site['papers'] + self.site['contacts']
        self.assertEqual(rows, OSC.sub('', SGR.sub('', static)).splitlines())
        self.assertEqual(times[0], 0)
        self.assertEqual(times, sorted(set(times)))
        self.assertGreater(len(times), len(rows))
        # Give a short terminal a moment to show the entire face before scrolling.
        last = max(i for i, (_, text) in enumerate(self.site['bodyFrames']) if re.search('[▀-▟]', text))
        self.assertGreaterEqual(times[last + 1] - times[last], 700)

    def test_width_cursor_and_history(self):
        for line in self.ansi.splitlines():
            self.assertLessEqual(columns(OSC.sub('', SGR.sub('', line))), 80)
        self.assertNotIn('\033', visible(self.ansi))
        self.assertEqual(self.ansi.count('\033]8;;'), 2 * self.ansi.count('\033]8;;\033\\'))
        frames = self.site['frames']
        self.assertEqual(frames[0][0], 0)
        self.assertLess(frames[-1][0], 1500)
        self.assertLess(sum(len(chunk.encode()) for _, chunk in frames), 80000)
        for _, chunk in frames:
            self.assertTrue(chunk.endswith('\n'))
            # Allow only local positioning, SGR and OSC 8. No clears or mode changes.
            self.assertNotIn('\033', re.sub(r'\033\[\d+[ABG]', '', visible(chunk)))

    def test_synchronization(self):
        original = self.page.find(".//section[@data-view='papers']/ul/li/a").text
        changed = build(
            HTML.replace(original, 'A revised title').replace('class="note"', 'class="note new"')
        )
        for key in ('markdown', 'plain', 'papers', 'plainPapers'):
            self.assertIn('A revised title', changed[key])
            self.assertNotIn(original, changed[key])
        self.assertEqual(changed['publications'][0]['title'], 'A revised title')
        self.assertEqual(changed['profile'].get('recruitment'), self.site['profile'].get('recruitment'))
        self.assertNotIn('recruitment', build(HTML.replace('class="note"', ''))['profile'])

    def test_repeated_labels_and_split_links(self):
        line = (
            '<p>paper <a href="a">paper</a> <a href="b">paper</a> <a href="c">' + 'word ' * 30 + '</a></p>'
        )
        result = build(HTML.replace('</section>', line + '</section>', 1))
        self.assertIn(f'paper [paper](<{safe_url("a")}>) [paper](<{safe_url("b")}>)', result['markdown'])
        self.assertEqual(OSC.findall(result['readme']).count(safe_url('c')), 30)

    def test_control_characters(self):
        dirty = HTML.replace('<p>', '<p>\033[2J\x9d52;c;test\a\u202e', 1)
        changed = build(dirty)
        for key in ('header', 'markdown', 'plain', 'plainHeader'):
            self.assertNotRegex(changed[key], r'\033\[2J|\x9d|\x07|\u202e')
        self.assertNotIn('\\u001b', json.dumps(changed['profile']))
        for value in ('javascript:alert(1)', 'data:,test', 'https://example.org/\033\\', 'mailto:x\r\n'):
            with self.assertRaises(ValueError):
                safe_url(value)


if __name__ == '__main__':
    unittest.main()
