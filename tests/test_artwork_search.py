"""Artwork acquisition (ADR 0124): candidates from every reachable source, owner picks.

Downloads are faked with in-memory images; the MusicBrainz/Discogs lookups return canned
documents. The endpoints are exercised through the test client on synthetic FLACs.
"""

import io
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

import app as tagwright
from pipeline import artwork_search
from pipeline.audio import open_audio

from .conftest import MakeFlac, MakeMp3


def _png(w: int, h: int, rgb: tuple[int, int, int]) -> bytes:
	buf = io.BytesIO()
	Image.new('RGB', (w, h), rgb).save(buf, format='PNG')
	return buf.getvalue()


FRONT_BIG = _png(1200, 1200, (200, 30, 30))
FRONT_SMALL = _png(500, 500, (30, 200, 30))
BACK_BIG = _png(1000, 1000, (30, 30, 200))


def _fake_downloads(monkeypatch: pytest.MonkeyPatch) -> None:
	images = {
		'/front-': FRONT_BIG,
		'/back-': BACK_BIG,
		'mh-1': FRONT_SMALL,
	}

	def fake_download(url: str, limit: int = artwork_search.MAX_IMAGE_BYTES) -> bytes:
		for key, data in images.items():
			if key in url:
				return data
		raise OSError(f'no fake image for {url}')

	monkeypatch.setattr(artwork_search, '_download', fake_download)
	monkeypatch.setattr(
		artwork_search,
		'_board_candidates',
		lambda name, url, artist, album, extract, seen, out: (
			artwork_search._candidate(
				name, 'front', f'https://example.invalid/{name}/mh-1', FRONT_SMALL, seen, out
			)
			if name == 'musichoarders'
			else None
		),
	)


def _album_with_ids(make_flac: MakeFlac) -> Path:
	album = tagwright.ROOT / 'Tagged Album'
	make_flac(
		album / '01.flac',
		TITLE='One',
		ARTIST='Test Artist',
		ALBUMARTIST='Test Artist',
		ALBUM='Test Album',
		MUSICBRAINZ_ALBUMID='rel-1',
		DISCOGS_RELEASE_ID='999',
	)
	return album


def test_suggest_ranks_and_dedupes(
	client: TestClient, make_flac: MakeFlac, monkeypatch: pytest.MonkeyPatch
) -> None:
	_fake_downloads(monkeypatch)
	album = _album_with_ids(make_flac)
	r = client.get('/api/artwork/suggest', params={'path': str(album)})
	assert r.status_code == 200, r.text
	body = r.json()
	kinds = [(c['kind'], c['source'], c['w']) for c in body['candidates']]
	assert kinds[0] == ('front', 'coverartarchive', 1200)
	assert ('back', 'coverartarchive', 1000) in kinds
	assert ('front', 'musichoarders', 500) in kinds
	assert 'coverartarchive' in body['sources']
	# Identify/suggest writes nothing.
	assert not open_audio(album / '01.flac').pictures


def test_apply_embeds_the_picked_candidate(
	client: TestClient,
	make_flac: MakeFlac,
	make_mp3: MakeMp3,
	monkeypatch: pytest.MonkeyPatch,
) -> None:
	_fake_downloads(monkeypatch)
	album = _album_with_ids(make_flac)
	make_mp3(album / '02.mp3', TITLE='Two')
	r = client.post(
		'/api/artwork/apply',
		json={
			'path': str(album),
			'url': 'https://coverartarchive.org/release/rel-1/front-1200',
			'kind': 'front',
		},
	)
	assert r.status_code == 200, r.text
	for f in (album / '01.flac', album / '02.mp3'):
		pics = open_audio(f).pictures
		assert len(pics) == 1 and pics[0].type == 3 and pics[0].data == FRONT_BIG


def test_suggest_without_ids_uses_boards_only(
	client: TestClient, make_flac: MakeFlac, monkeypatch: pytest.MonkeyPatch
) -> None:
	_fake_downloads(monkeypatch)
	album = tagwright.ROOT / 'Plain Album'
	make_flac(album / '01.flac', TITLE='One', ARTIST='Test Artist', ALBUM='Test Album')
	r = client.get('/api/artwork/suggest', params={'path': str(album)})
	assert r.status_code == 200, r.text
	body = r.json()
	assert [c['source'] for c in body['candidates']] == ['musichoarders']
