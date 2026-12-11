"""General web image search artwork source (ADR 0129).

The endpoint is the configured SearXNG; JSON responses and downloads are faked, the
artist/album come from synthetic FLAC tags, and the manual board links are not involved.
"""

import io
import json

import pytest
from fastapi.testclient import TestClient
from PIL import Image

import app as tagwright
from pipeline import artwork_search

from .conftest import MakeFlac


def _png(w: int, h: int, rgb: tuple[int, int, int]) -> bytes:
	buf = io.BytesIO()
	Image.new('RGB', (w, h), rgb).save(buf, format='PNG')
	return buf.getvalue()


GENERIC = _png(600, 600, (180, 180, 180))
GOOD = _png(1600, 1600, (40, 180, 40))


def test_image_search_contributes_ranked_front(
	client: TestClient, make_flac: MakeFlac, monkeypatch: pytest.MonkeyPatch
) -> None:
	monkeypatch.setenv('TAGWRIGHT_IMAGE_SEARCH_URL', 'http://searxng-search:8080/search')
	seen_queries: list[str] = []

	def fake_get_bytes(url: str, limit: int) -> bytes:
		assert 'searxng-search:8080/search' in url
		assert 'format=json' in url
		assert 'categories=images' in url
		seen_queries.append(url)
		return json.dumps(
			{
				'results': [
					{
						'engine': 'lucide',
						'title': 'an icon',
						'img_src': 'https://example.invalid/icon.svg',
					},
					{
						'engine': 'wikicommons.images',
						'title': 'Test Artist Test Album cover',
						'img_src': 'https://example.invalid/cover.png',
					},
				]
			}
		).encode()

	def fake_download(url: str, limit: int = artwork_search.MAX_IMAGE_BYTES) -> bytes:
		if url.endswith('icon.svg'):
			return GENERIC
		if url.endswith('cover.png'):
			return GOOD
		raise OSError(f'no fake image for {url}')

	monkeypatch.setattr(artwork_search.boards, 'get_bytes', fake_get_bytes)
	monkeypatch.setattr(artwork_search, '_download', fake_download)
	monkeypatch.setattr(artwork_search, '_caa_candidates', lambda *a, **kw: None)
	monkeypatch.setattr(artwork_search, '_discogs_candidates', lambda *a, **kw: None)
	monkeypatch.setattr(artwork_search, '_itunes_candidates', lambda *a, **kw: None)
	monkeypatch.setattr(artwork_search, '_amazon_candidates', lambda *a, **kw: None)
	monkeypatch.setattr(artwork_search, '_board_candidates', lambda *a, **kw: None)

	album = tagwright.ROOT / 'IS Album'
	make_flac(
		album / '01.flac',
		TITLE='One',
		ARTIST='Test Artist',
		ALBUMARTIST='Test Artist',
		ALBUM='Test Album',
	)
	r = client.get('/api/artwork/suggest', params={'path': str(album)})
	assert r.status_code == 200, r.text
	body = r.json()
	images = [c for c in body['candidates'] if c['source'] == 'image-search']
	assert len(images) == 1
	assert images[0]['w'] == 1600 and images[0]['kind'] == 'front'
	assert 'image-search' in body['sources']
	assert seen_queries


def test_image_search_disabled_without_endpoint(
	monkeypatch: pytest.MonkeyPatch,
) -> None:
	monkeypatch.delenv('TAGWRIGHT_IMAGE_SEARCH_URL', raising=False)
	out: list[dict] = []
	artwork_search._image_search_candidates('Test Artist', 'Test Album', set(), out)
	assert out == []
