"""AcoustID identification, plan/apply and the M4A/Opus/Ogg seam (ADR 0122).

The network and the fingerprint tools are faked: fingerprint_of and lookup are replaced, and the
MusicBrainz release comes from a canned raw document. Files are the synthetic FLACs of the other
suites; format adapters are exercised on whatever soundfile can write here, and skip otherwise.
"""

from pathlib import Path

import numpy as np
import pytest
import soundfile as sf
from fastapi.testclient import TestClient
from mutagen.mp4 import MP4Cover

import app as tagwright
from pipeline import acoustid
from pipeline.audio import is_audio, open_audio
from pipeline.mp4audio import _cover_of

from .conftest import MakeFlac


def _raw_release() -> dict:
	def track(number: int, title: str) -> dict:
		return {
			'id': f'track-{number}',
			'position': number,
			'title': title,
			'recording': {
				'id': f'rec-{number}',
				'title': title,
				'artist-credit': [
					{'artist': {'id': 'artist-1', 'name': 'Test Artist'}, 'joinphrase': ''}
				],
			},
		}

	return {
		'id': 'rel-1',
		'title': 'Test Album',
		'date': '2020-05-01',
		'release-group': {'id': 'rg-1'},
		'artist-credit': [{'artist': {'id': 'artist-1', 'name': 'Test Artist'}, 'joinphrase': ''}],
		'media': [{'position': 1, 'tracks': [track(1, 'One'), track(2, 'Two')]}],
	}


def _fake_identify(monkeypatch: pytest.MonkeyPatch) -> None:
	"""a.flac matches rec-2 by fingerprint; b.flac matches nothing (position fallback)."""

	def fake_fingerprint(path: Path) -> tuple[int, str, bool]:
		return 180, f'AQ-{path.name}', False

	def fake_lookup(duration: int, fingerprint: str) -> list[dict]:
		if fingerprint == 'AQ-a.flac':
			return [
				{
					'score': 0.99,
					'recordings': [{'id': 'rec-2', 'releases': [{'id': 'rel-1'}]}],
				}
			]
		return []

	monkeypatch.setattr(acoustid, 'fingerprint_of', fake_fingerprint)
	monkeypatch.setattr(acoustid, 'lookup', fake_lookup)
	monkeypatch.setattr(acoustid.mb_api, 'fetch_release', lambda mbid: _raw_release())


def _junk_album(make_flac: MakeFlac) -> Path:
	album = tagwright.ROOT / 'Unknown Album'
	make_flac(album / 'a.flac', TITLE='junk a', ARTIST='junk')
	make_flac(album / 'b.flac', TITLE='junk b', ARTIST='junk')
	return album


def test_identify_aligns_by_recording_then_position(
	client: TestClient, make_flac: MakeFlac, monkeypatch: pytest.MonkeyPatch
) -> None:
	_fake_identify(monkeypatch)
	album = _junk_album(make_flac)
	r = client.post('/api/acoustid/identify', json={'path': str(album)})
	assert r.status_code == 200, r.text
	plan = r.json()
	assert plan['kind'] == 'tagwright-plan'
	assert plan['release']['id'] == 'rel-1'
	assert plan['confidence'] == 1.0
	by_name = {Path(e['path']).name: e for e in plan['files']}
	assert by_name['a.flac']['method'] == 'recording'
	assert by_name['a.flac']['tags']['TITLE'] == ['Two']
	assert by_name['a.flac']['tags']['MUSICBRAINZ_ALBUMID'] == ['rel-1']
	assert by_name['a.flac']['tags']['MUSICBRAINZ_RELEASE_GROUPID'] == ['rg-1']
	assert by_name['a.flac']['target'] == 'Test_Artist/Test_Album/01_02_Two.flac'
	assert by_name['b.flac']['method'] == 'position'
	assert by_name['b.flac']['tags']['TITLE'] == ['One']
	# Identify writes nothing.
	assert open_audio(album / 'a.flac').tags['TITLE'] == ['junk a']


def test_plan_apply_dry_run_then_apply(
	client: TestClient,
	make_flac: MakeFlac,
	monkeypatch: pytest.MonkeyPatch,
	tmp_path: Path,
) -> None:
	_fake_identify(monkeypatch)
	monkeypatch.setattr(tagwright, 'DATA', tmp_path / 'data')
	album = _junk_album(make_flac)
	plan = client.post('/api/acoustid/identify', json={'path': str(album)}).json()

	dry = client.post('/api/plan/apply', json={'plan': plan})
	assert dry.status_code == 200, dry.text
	assert dry.json()['applied'] is False
	assert open_audio(album / 'a.flac').tags['TITLE'] == ['junk a']

	done = client.post('/api/plan/apply', json={'plan': plan, 'apply': True})
	assert done.status_code == 200, done.text
	body = done.json()
	assert body['applied'] is True and body['failures'] == 0
	moved = tagwright.ROOT / 'Test_Artist' / 'Test_Album' / '01_02_Two.flac'
	assert moved.is_file() and not (album / 'a.flac').exists()
	audio = open_audio(moved)
	assert audio.tags['TITLE'] == ['Two']
	assert audio.tags['MUSICBRAINZ_ALBUMID'] == ['rel-1']
	assert audio.tags['ACOUSTID_FINGERPRINT'] == ['AQ-a.flac']
	journal = (tmp_path / 'data' / 'journal.jsonl').read_text()
	assert journal.count('"WROTE"') == 2 and '"verified": true' in journal


def test_plan_apply_refuses_to_overwrite(
	client: TestClient, make_flac: MakeFlac, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
	_fake_identify(monkeypatch)
	monkeypatch.setattr(tagwright, 'DATA', tmp_path / 'data')
	album = _junk_album(make_flac)
	plan = client.post('/api/acoustid/identify', json={'path': str(album)}).json()
	blocker = tagwright.ROOT / 'Test_Artist' / 'Test_Album' / '01_02_Two.flac'
	make_flac(blocker, TITLE='keep me')
	done = client.post('/api/plan/apply', json={'plan': plan, 'apply': True})
	body = done.json()
	assert body['failures'] == 1
	# The refused file's tags were not touched, and the blocker is intact.
	assert open_audio(album / 'a.flac').tags['TITLE'] == ['junk a']
	assert open_audio(blocker).tags['TITLE'] == ['keep me']


def test_title_duration_fallback_when_acoustid_has_no_match(
	client: TestClient, make_flac: MakeFlac, monkeypatch: pytest.MonkeyPatch
) -> None:
	monkeypatch.setattr(acoustid, 'fingerprint_of', lambda path: (180, f'AQ-{path.name}', False))
	monkeypatch.setattr(acoustid, 'lookup', lambda duration, fingerprint: [])
	monkeypatch.setattr(acoustid.mb_api, 'fetch_release', lambda mbid: _raw_release())

	def fake_search(path: str, **params) -> dict:
		assert path == '/recording'
		return {
			'recordings': [
				{
					'id': 'rec-2',
					'title': 'Two',
					'length': 180000,
					'releases': [{'id': 'rel-1'}],
				}
			]
		}

	monkeypatch.setattr(acoustid.mb_api, 'get', fake_search)
	album = tagwright.ROOT / 'Fallback Album'
	make_flac(album / 'one.flac', TITLE='Two', ARTIST='junk')

	r = client.post('/api/acoustid/identify', json={'path': str(album)})
	assert r.status_code == 200, r.text
	plan = r.json()
	assert plan['match']['title'] == 1
	assert plan['files'][0]['method'] == 'title'
	assert plan['files'][0]['tags']['TITLE'] == ['Two']
	assert plan['files'][0]['tags']['MUSICBRAINZ_ALBUMID'] == ['rel-1']


def test_title_duration_fallback_strips_trailing_parenthetical(
	client: TestClient, make_flac: MakeFlac, monkeypatch: pytest.MonkeyPatch
) -> None:
	monkeypatch.setattr(acoustid, 'fingerprint_of', lambda path: (180, f'AQ-{path.name}', False))
	monkeypatch.setattr(acoustid, 'lookup', lambda duration, fingerprint: [])
	monkeypatch.setattr(acoustid.mb_api, 'fetch_release', lambda mbid: _raw_release())
	queries: list[str] = []

	def fake_search(path: str, **params) -> dict:
		assert path == '/recording'
		queries.append(str(params.get('query', '')))
		if 'Two (Tribute)' in queries[-1]:
			return {'recordings': []}
		return {
			'recordings': [
				{
					'id': 'rec-2',
					'title': 'Two',
					'length': 180000,
					'releases': [{'id': 'rel-1'}],
				}
			]
		}

	monkeypatch.setattr(acoustid.mb_api, 'get', fake_search)
	album = tagwright.ROOT / 'Parenthetical Album'
	make_flac(album / 'one.flac', TITLE='Two (Tribute)', ARTIST='junk')

	r = client.post('/api/acoustid/identify', json={'path': str(album)})
	assert r.status_code == 200, r.text
	assert queries[0].endswith('"Two (Tribute)"')
	assert queries[1].endswith('"Two"')
	plan = r.json()
	assert plan['match']['title'] == 1
	assert plan['files'][0]['method'] == 'title'
	assert plan['files'][0]['tags']['TITLE'] == ['Two']


def test_organize_scan_flags_misplaced_album(client: TestClient, make_flac: MakeFlac) -> None:
	album = tagwright.ROOT / 'Some Folder'
	make_flac(
		album / '01.flac',
		TITLE='One',
		ARTIST='Test Artist',
		ALBUMARTIST='Test Artist',
		ALBUM='Test Album',
		TRACKNUMBER='1',
		DISCNUMBER='1',
	)
	r = client.get('/api/organize/scan')
	assert r.status_code == 200, r.text
	body = r.json()
	assert body['count'] == 1
	assert any('misplaced' in p for p in body['albums'][0]['problems'])


def test_fingerprint_of_prefers_existing_tag(make_flac: MakeFlac, tmp_path: Path) -> None:
	f = make_flac(tmp_path / 'x.flac', ACOUSTID_FINGERPRINT='AQexisting')
	duration, fingerprint, tagged = acoustid.fingerprint_of(f)
	assert (fingerprint, tagged) == ('AQexisting', True)
	assert duration == 0  # a 0.2 s synthetic file rounds to 0; no tool was needed


def test_mp4_cover_reads_as_picture() -> None:
	cover = MP4Cover(b'\xff\xd8\xff\xe0data', imageformat=MP4Cover.FORMAT_JPEG)
	pic = _cover_of(cover)
	assert pic.type == 3 and pic.mime == 'image/jpeg' and pic.data.startswith(b'\xff\xd8')


@pytest.mark.parametrize(
	('suffix', 'fmt', 'subtype'),
	[
		('.m4a', 'MP4', 'AAC'),
		('.opus', 'OGG', 'OPUS'),
		('.ogg', 'OGG', 'VORBIS'),
	],
)
def test_format_adapter_roundtrip(tmp_path: Path, suffix: str, fmt: str, subtype: str) -> None:
	if fmt not in sf.available_formats():
		pytest.skip(f'soundfile cannot write {fmt} here')
	path = tmp_path / f'a{suffix}'
	try:
		sf.write(path, np.zeros(4410, dtype='int16'), 44100, format=fmt, subtype=subtype)
	except Exception:
		pytest.skip(f'soundfile cannot write {fmt}/{subtype} here')
	assert is_audio(path.name)
	audio = open_audio(path)
	if audio.tags is None:
		audio.add_tags()
	audio['TITLE'] = ['Round Trip']
	audio['MUSICBRAINZ_ALBUMID'] = ['rel-1']
	audio.save()
	again = open_audio(path)
	assert again.tags['TITLE'] == ['Round Trip']
	assert again.tags['MUSICBRAINZ_ALBUMID'] == ['rel-1']
	assert again.info.channels == 1
