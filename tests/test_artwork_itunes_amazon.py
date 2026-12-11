"""Artwork acquisition from iTunes and Amazon (ADR 0127): two more front-cover sources.

iTunes is the Search API (best title/artist match, 1200px via the artworkUrl100 suffix rewrite);
Amazon is the storefront search page's product images at full size. Downloads are faked.
"""

import io
import json
from pathlib import Path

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


ITUNES_IMG = _png(1200, 1200, (220, 40, 40))
AMAZON_IMG = _png(1500, 1500, (40, 220, 40))


def _album(make_flac: MakeFlac) -> Path:
	album = tagwright.ROOT / 'T Album'
	make_flac(
		album / '01.flac',
		TITLE='One',
		ARTIST='Test Artist',
		ALBUMARTIST='Test Artist',
		ALBUM='Test Album',
	)
	return album


def test_itunes_candidate_comes_from_the_best_match(
	client: TestClient, make_flac: MakeFlac, monkeypatch: pytest.MonkeyPatch
) -> None:
	def fake_download(url: str, limit: int = artwork_search.MAX_IMAGE_BYTES) -> bytes:
		if 'itunes.apple.com/search' in url:
			return json.dumps(
				{
					'results': [
						{
							'artistName': 'Someone Else',
							'collectionName': 'Test Album Covers',
							'artworkUrl100': 'https://is1-ssl.mzstatic.com/image/thumb/wrong/100x100bb.jpg',
						},
						{
							'artistName': 'Test Artist',
							'collectionName': 'Test Album',
							'artworkUrl100': 'https://is1-ssl.mzstatic.com/image/thumb/right/100x100bb.jpg',
						},
					]
				}
			).encode()
		if 'mzstatic.com' in url:
			assert url.endswith('/1200x1200bb.jpg')
			return ITUNES_IMG
		raise OSError(f'no fake image for {url}')

	monkeypatch.setattr(artwork_search, '_download', fake_download)
	monkeypatch.setattr(artwork_search, '_board_candidates', lambda *a, **kw: None)
	monkeypatch.setattr(artwork_search, '_amazon_candidates', lambda *a, **kw: None)
	album = _album(make_flac)

	r = client.get('/api/artwork/suggest', params={'path': str(album)})
	assert r.status_code == 200, r.text
	body = r.json()
	itunes = [c for c in body['candidates'] if c['source'] == 'itunes']
	assert len(itunes) == 1
	assert itunes[0]['w'] == 1200 and itunes[0]['kind'] == 'front'
	assert '/right/1200x1200bb.jpg' in itunes[0]['url']


def test_amazon_candidate_uses_the_full_size_image(
	client: TestClient, make_flac: MakeFlac, monkeypatch: pytest.MonkeyPatch
) -> None:
	seen: set[str] = set()
	out: list[dict] = []
	page = (
		'<img src="https://m.media-amazon.com/images/I/41EpeD7d2fL._AC_SX148_SY213_QL70_.jpg">'
		'<img srcset="https://m.media-amazon.com/images/I/41EpeD7d2fL._SX1600_AC_.jpg 1x">'
	)

	class FakeResponse:
		def read(self, n: int = -1) -> bytes:
			return page.encode()

		def __enter__(self):
			return self

		def __exit__(self, *a: object) -> None:
			return None

	import urllib.request as _u

	monkeypatch.setattr(
		_u,
		'urlopen',
		lambda req, timeout=30: FakeResponse(),  # the search page
	)

	def fake_download(url: str, limit: int = artwork_search.MAX_IMAGE_BYTES) -> bytes:
		if 'media-amazon.com' in url:
			return AMAZON_IMG
		raise OSError(f'no fake image for {url}')

	monkeypatch.setattr(artwork_search, '_download', fake_download)
	artwork_search._amazon_candidates('Test Artist', 'Test Album', seen, out)
	assert len(out) == 1
	assert out[0]['source'] == 'amazon' and out[0]['w'] == 1500
	assert '_SX1600_' in out[0]['url']
