import re
import unittest
from html.parser import HTMLParser
from pathlib import Path

SITE = Path(__file__).resolve().parents[1] / 'site'


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = []

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))


class SiteTests(unittest.TestCase):
    def page(self):
        entry = SITE / 'index.html'
        self.assertTrue(entry.is_file(), 'Public poetry page has not been built')
        page = Page()
        page.feed(entry.read_text())
        return page.tags

    def test_reading_navigation_and_local_assets(self):
        tags = self.page()
        ids = [attrs['id'] for _, attrs in tags if 'id' in attrs]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue({'poems', 'translations', 'audio', 'about'} <= set(ids))
        self.assertGreaterEqual(sum(tag == 'details' for tag, _ in tags), 3)
        for _, attrs in tags:
            for k in ('href', 'src'):
                value = attrs.get(k, '')
                if value.startswith('#'):
                    self.assertIn(value[1:], ids)
                elif value and ':' not in value:
                    resource = SITE / value
                    self.assertTrue(resource.is_file() or (value.endswith('/') and (resource / 'index.html').is_file()), value)

    def test_bilingual_reading_and_demo_recordings(self):
        tags = self.page()
        self.assertTrue(any(attrs.get('lang') == 'es' for _, attrs in tags))
        audio = [attrs for tag, attrs in tags if tag == 'audio']
        self.assertGreaterEqual(len(audio), 2)
        for attrs in audio:
            self.assertIn('controls', attrs)
            self.assertNotIn('autoplay', attrs)
            self.assertGreater((SITE / attrs['src']).stat().st_size, 4096)

    def test_style_choices_have_css_rules(self):
        tags = self.page()
        themes = {attrs['value'] for tag, attrs in tags if tag == 'option'}
        css = (SITE / 'styles.css').read_text()
        self.assertEqual(themes, {'tamayo', 'book', 'archive', 'night'})
        self.assertEqual(set(re.findall(r'data-theme="(\w+)"', css)), themes)
        self.assertTrue(any(tag == 'label' and attrs.get('for') == 'theme' for tag, attrs in tags))

    def test_gallery_keeps_reading_and_removes_classic(self):
        tags = self.page()
        self.assertTrue(any(tag == 'a' and attrs.get('class') == 'solid' and attrs.get('href') == '#poems' for tag, attrs in tags))
        self.assertFalse(any(tag == 'a' and attrs.get('href', '').startswith('classic') for tag, attrs in tags))
        self.assertTrue(any(tag == 'link' and attrs.get('href') == 'gallery.css' for tag, attrs in tags))
        self.assertFalse((SITE / 'classic' / 'index.html').exists())

    def test_poetry_catalog_lists_ten_collapsed_publications(self):
        tags = self.page()
        start = next(i for i, (_, attrs) in enumerate(tags) if attrs.get('id') == 'poems')
        end = next(i for i, (_, attrs) in enumerate(tags) if attrs.get('id') == 'translations')
        poems = tags[start:end]
        entries = [attrs for tag, attrs in poems if tag == 'details']
        self.assertEqual(len(entries), 10)
        self.assertEqual(len({attrs.get('id') for attrs in entries if attrs.get('id')}), 10)
        self.assertTrue(all('open' not in attrs for attrs in entries))
        self.assertEqual(sum(tag == 'summary' for tag, _ in poems), 10)
        self.assertEqual(sum(tag == 'p' and attrs.get('class') == 'verse' for tag, attrs in poems), 10)

    def test_public_copy_leaves_only_reader_facing_demo_labels(self):
        html = (SITE / 'index.html').read_text()
        for phrase in ('заменим на материалы автора', 'Контакт добавим', 'Учебный пример', 'не перевод клиента', 'Здесь появится', 'Здесь можно будет разместить'):
            self.assertNotIn(phrase, html)
        self.assertIn('Демонстрационная версия', html)

    def test_tamayo_is_the_default_with_original_art(self):
        tags = self.page()
        self.assertEqual(next(attrs.get('data-theme') for tag, attrs in tags if tag == 'html'), 'tamayo')
        self.assertEqual([attrs.get('value') for tag, attrs in tags if tag == 'option' and 'selected' in attrs], ['tamayo'])
        art = next((attrs for tag, attrs in tags if tag == 'img' and attrs.get('src') == 'assets/pigments.svg'), None)
        self.assertIsNotNone(art, 'Default theme needs its own illustration')
        self.assertTrue(art and art.get('alt'))

    def test_cover_links_use_svg_not_emoji_candidates(self):
        html = (SITE / 'index.html').read_text()
        links = html.split('<div class="entry-links">', 1)[1].split('</div>', 1)[0]
        self.assertNotIn('↘', links)
        self.assertEqual(links.count('<svg'), 2)
        self.assertEqual(links.count('aria-hidden="true"'), 2)
        self.assertIn('href="#poems"', links)
        self.assertIn('href="#audio"', links)


if __name__ == '__main__':
    unittest.main()
