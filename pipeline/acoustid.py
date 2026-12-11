"""AcoustID identification and the reviewed plan/apply pass (ADR 0122).

The fingerprint step of the pipeline only *writes* fingerprints (fpscan). Identification is the
other half: fingerprint a file, ask api.acoustid.org which MusicBrainz recordings it matches,
vote for the release those recordings belong to, and align the album's files to that release's
tracks. The result is a plan — tags and target paths, nothing written — which `apply_plan`
executes after review: tags written and read back, files moved into the organized layout, every
step journalled. A target that already exists refuses the file before anything is written.
"""

import datetime
import hashlib
import json
import logging
import re
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path

from pipeline import musicbrainz as mb_api
from pipeline.audio import open_audio
from pipeline.http import ApiError, RateLimitedApi
from pipeline.naming import bliss_album, bliss_name
from pipeline.tagio import upper_tags
from pipeline.tools import StepError, tool

log = logging.getLogger(__name__)

USER_AGENT = mb_api.USER_AGENT

api = RateLimitedApi(
	name='AcoustID',
	base='https://api.acoustid.org/v2',
	headers=lambda: {'User-Agent': USER_AGENT},
	interval=1.1,
	retries=2,
	backoff=5.0,
	retry_codes=(429, 503),
	retry_network=True,
)


def _key() -> str:
	return ''


def configure(key: Callable[[], str]) -> None:
	"""Set where the API key comes from (the settings or the environment); called once at start-up."""
	global _key
	_key = key


def _run_tool(args: list[str], what: str) -> subprocess.CompletedProcess:
	try:
		return subprocess.run(args, capture_output=True, text=True, timeout=300)
	except (OSError, subprocess.TimeoutExpired) as e:
		raise StepError(f'{what} could not run: {e}') from e


def fingerprint_of(path: Path) -> tuple[int, str, bool]:
	"""(duration seconds, fingerprint, already tagged) for one file.

	The tag if the file carries one; else fpscan's report (no write), and for what fpscan cannot
	decode (Opus) fpcalc's. Both fingerprint the first 120 seconds, what AcoustID matches on.
	"""
	audio = open_audio(path)
	try:
		duration = int(round(float(audio.info.length)))
	except (AttributeError, TypeError, ValueError):
		duration = 0
	tags = upper_tags(audio)
	for key in ('ACOUSTID_FINGERPRINT', 'ACOUSTID FINGERPRINT'):
		if tags.get(key):
			return duration, tags[key][0], True
	try:
		out = _run_tool([tool('fpscan'), str(path)], 'fpscan')
	except StepError:
		out = None
	if out is not None:
		for line in out.stdout.splitlines():
			fields = line.split('\t')
			if len(fields) >= 3 and fields[-1].startswith('AQ'):
				return duration, fields[-1], False
	out = _run_tool([tool('fpcalc'), '-length', '120', str(path)], 'fpcalc')
	found: dict[str, str] = {}
	for line in out.stdout.splitlines():
		if '=' in line:
			name, value = line.split('=', 1)
			found[name.strip().upper()] = value.strip()
	if 'FINGERPRINT' in found:
		return int(float(found.get('DURATION') or duration or 0)), found['FINGERPRINT'], False
	raise StepError(f'no fingerprint for {path.name}')


def lookup(duration: int, fingerprint: str) -> list[dict]:
	"""AcoustID results for one fingerprint: recordings with their releases, best score first."""
	if not _key():
		raise ApiError(400, 'AcoustID API key not set (Settings or ACOUSTID_API_KEY)')
	doc = api.get(
		'/lookup',
		client=_key(),
		duration=duration,
		fingerprint=fingerprint,
		meta='recordings releases',
	)
	if doc.get('status') != 'ok':
		message = (doc.get('error') or {}).get('message', 'lookup failed')
		raise ApiError(502, f'AcoustID: {message}')
	return doc.get('results') or []


def _norm_text(value: str) -> str:
	normalized = ''.join(c if c.isalnum() else ' ' for c in value.casefold())
	return ' '.join(normalized.split())


def _title_variants(title: str) -> list[str]:
	"""The file title, plus its form with one trailing parenthetical removed.

	Ripper tags often carry annotations such as ``Song (Artist Tribute)`` while MusicBrainz
	calls the recording simply ``Song``.  The fallback tries the full title first.
	"""
	variants = [title.strip()]
	match = re.match(r'^(.*?)\s*\([^()]*\)\s*$', title.strip())
	if match and match.group(1).strip():
		variants.append(match.group(1).strip())
	return variants


def _fallback_matches(path: Path, entry: dict, votes: dict[str, float], duration_hint: int = 0) -> None:
	"""Conservative MusicBrainz fallback for files AcoustID did not match.

	This is used only when AcoustID returns no usable recordings for a file.  It requires
	an exact normalized title match and a recording length within five seconds.  Several
	candidate recordings are acceptable for voting, but the file is later aligned only
	when the winning release contains one of those exact recording IDs.
	"""
	title = ''
	try:
		audio = open_audio(path)
		tags = upper_tags(audio)
		title = (tags.get('TITLE') or [''])[0].strip()
	except Exception:
		pass
	# Prefer a plausible audio duration; tiny/placeholder lengths fall back to the fingerprint duration.
	duration = 0
	try:
		duration = int(round(float(audio.info.length)))
	except Exception:
		pass
	if not duration or duration < 5:
		duration = duration_hint
	if not title or not duration:
		return
	try:
		doc = mb_api.get('/recording', query=f'recording:"{title}"', limit=25)
	except ApiError:
		return
	candidates = [
		r
		for r in (doc.get('recordings') or [])
		if isinstance(r.get('length'), (int, float))
		and abs(int(round(r['length'] / 1000)) - duration) <= 5
	]
	if not candidates:
		# One retry without a trailing parenthetical annotation, e.g.
		# "A Body Goes Down (Jeff Buckley Tribute)" -> "A Body Goes Down".
		for query_title in _title_variants(title)[1:]:
			try:
				doc = mb_api.get('/recording', query=f'recording:"{query_title}"', limit=25)
			except ApiError:
				return
			candidates = [
				r
				for r in (doc.get('recordings') or [])
				if isinstance(r.get('length'), (int, float))
				and abs(int(round(r['length'] / 1000)) - duration) <= 5
			]
			if candidates:
				break
	accepted_titles = {_norm_text(v) for v in _title_variants(title)}
	for recording in candidates:
		if _norm_text(str(recording.get('title') or '')) not in accepted_titles:
			continue
		recording_id = recording.get('id')
		if not recording_id:
			continue
		entry['recording'] = recording_id
		entry['score'] = None
		entry['method'] = 'title'
		for release in recording.get('releases') or []:
			release_id = release.get('id')
			if release_id:
				votes[release_id] = votes.get(release_id, 0.0) + 0.5
		break


def _credit(credit: list | None) -> tuple[str, list[str]]:
	"""(display name, artist ids) from a MusicBrainz or AcoustID artist-credit list."""
	names: list[str] = []
	ids: list[str] = []
	for item in credit or []:
		if not isinstance(item, dict):
			continue
		artist = item.get('artist') if isinstance(item.get('artist'), dict) else item
		name = artist.get('name') or item.get('name') or ''
		if name:
			names.append(name + str(item.get('joinphrase') or ''))
		if artist.get('id'):
			ids.append(str(artist['id']))
	name = ''.join(names).strip().rstrip(', ')
	return name, ids


def _release_tracks(raw: dict) -> list[dict]:
	tracks = []
	for medium in raw.get('media') or []:
		for track in medium.get('tracks') or []:
			recording = track.get('recording') or {}
			tracks.append(
				{
					'id': track.get('id', ''),
					'recording': recording.get('id', ''),
					'disc': medium.get('position', 1),
					'position': track.get('position', 0),
					'title': track.get('title') or recording.get('title', ''),
					'artists': _credit(recording.get('artist-credit')),
				}
			)
	return tracks


def build_plan(album: Path, files: list[Path], base: Path) -> dict:
	"""Identify one album folder against AcoustID + MusicBrainz and return the plan (no writes).

	Files are aligned to the winning release by recording ID where AcoustID matched one; the
	rest align by position when exactly as many files as tracks remain. Anything else is
	reported unmatched with no tags, so a review can refuse it.
	"""
	votes: dict[str, float] = {}
	matched: list[dict] = []
	for path in files:
		duration, fingerprint, tagged = fingerprint_of(path)
		entry: dict = {
			'path': str(path),
			'relative': path.relative_to(base).as_posix(),
			'method': 'unmatched',
			'score': None,
			'recording': None,
			'fingerprint': fingerprint,
			'fp_tagged': tagged,
			'tags': {},
			'target': path.relative_to(base).as_posix(),
		}
		results = lookup(duration, fingerprint)
		if results:
			best = results[0]
			recordings = best.get('recordings') or []
			if recordings:
				recording = recordings[0]
				entry['score'] = float(best.get('score') or 0)
				entry['recording'] = recording.get('id')
				releases = recording.get('releases') or []
				if not releases and recording.get('id'):
					# AcoustID lists no releases for this recording; MusicBrainz knows them.
					try:
						doc = mb_api.get(f'/recording/{recording["id"]}', inc='releases')
						releases = doc.get('releases') or []
					except ApiError:
						releases = []
				for release in releases:
					if release.get('id'):
						votes[release['id']] = votes.get(release['id'], 0) + entry['score']
		if not entry['recording']:
			_fallback_matches(path, entry, votes, duration)
		matched.append(entry)
	if not votes:
		raise ApiError(422, f'AcoustID matched no MusicBrainz release for {album.name}')
	release_id = max(votes, key=lambda rid: votes[rid])
	raw = mb_api.fetch_release(release_id)
	if raw is None:
		raise ApiError(502, f'MusicBrainz release {release_id} could not be fetched')
	tracks = _release_tracks(raw)
	albumartist, albumartist_ids = _credit(raw.get('artist-credit'))
	if not albumartist and tracks:
		albumartist, albumartist_ids = tracks[0]['artists']
	release_group = (raw.get('release-group') or {}).get('id', '')
	by_recording = {t['recording']: t for t in tracks if t['recording']}
	used: set[int] = set()
	for entry in matched:
		track = by_recording.get(entry['recording'] or '')
		if track is None:
			continue
		index = tracks.index(track)
		if index in used:
			continue
		used.add(index)
		if entry['method'] != 'title':
			entry['method'] = 'recording'
		entry['track'] = index
	remaining_files = [e for e in matched if e['method'] == 'unmatched']
	remaining_tracks = [i for i in range(len(tracks)) if i not in used]
	if remaining_files and len(remaining_files) == len(remaining_tracks):
		for entry, index in zip(remaining_files, remaining_tracks, strict=True):
			entry['method'] = 'position'
			entry['track'] = index
	for entry in matched:
		if entry['method'] == 'unmatched':
			continue
		track = tracks[entry.pop('track')]
		name, ids = track['artists']
		tags: dict[str, list[str]] = {
			'TITLE': [track['title']],
			'ARTIST': [name or albumartist],
			'ALBUMARTIST': [albumartist],
			'ALBUM': [raw.get('title', '')],
			'TRACKNUMBER': [str(track['position'])],
			'DISCNUMBER': [str(track['disc'])],
			'MUSICBRAINZ_ALBUMID': [release_id],
			'MUSICBRAINZ_RELEASETRACKID': [track['id']] if track['id'] else [],
			'MUSICBRAINZ_ARTISTID': ids or albumartist_ids,
			'MUSICBRAINZ_ALBUMARTISTID': albumartist_ids,
		}
		if release_group:
			tags['MUSICBRAINZ_RELEASE_GROUPID'] = [release_group]
		if raw.get('date'):
			tags['DATE'] = [str(raw['date'])]
		if not entry['fp_tagged'] and entry['fingerprint']:
			tags['ACOUSTID_FINGERPRINT'] = [entry['fingerprint']]
		entry['tags'] = {k: v for k, v in tags.items() if v}
		target_album = bliss_album(entry['tags']).lstrip('/')
		target_name = bliss_name(entry['tags'])
		if target_album and target_name:
			entry['target'] = (
				f'{target_album}/{Path(target_name).stem}{Path(entry["path"]).suffix.lower()}'
			)
	scores = [e['score'] for e in matched if e['score'] is not None]
	counts = {
		method: sum(1 for e in matched if e['method'] == method)
		for method in ('recording', 'position', 'title', 'unmatched')
	}
	plan = {
		'kind': 'tagwright-plan',
		'version': 1,
		'album': str(album),
		'release': {
			'id': release_id,
			'title': raw.get('title', ''),
			'artist': albumartist,
			'date': raw.get('date', ''),
			'releasegroupid': release_group,
		},
		'confidence': (counts['recording'] + counts['position'] + counts['title']) / len(matched)
		if matched
		else 0,
		'match': {
			**counts,
			'mean_score': round(sum(scores) / len(scores), 4) if scores else None,
		},
		'files': matched,
	}
	log.info(
		'identified %s as %s (%s): %s',
		album.name,
		release_id,
		raw.get('title', ''),
		counts,
	)
	return plan


def _sha256(path: Path) -> str:
	digest = hashlib.sha256()
	with path.open('rb') as fh:
		for block in iter(lambda: fh.read(1024 * 1024), b''):
			digest.update(block)
	return digest.hexdigest()


def _journal(journal_path: Path, record: dict) -> None:
	journal_path.parent.mkdir(parents=True, exist_ok=True)
	with journal_path.open('a', encoding='utf-8') as fh:
		fh.write(json.dumps(record, ensure_ascii=False) + '\n')


def apply_plan(plan: dict, roots: tuple[Path, ...], *, apply: bool, journal_path: Path) -> dict:
	"""Execute a reviewed plan: dry-run unless `apply`. Tags are verified by reading back;
	files move under their current root and never overwrite; every outcome is journalled."""
	results: list[dict] = []
	failures = 0
	for entry in plan.get('files') or []:
		path = Path(entry.get('path', ''))
		record: dict = {
			'at': datetime.datetime.now(datetime.UTC).isoformat(),
			'path': entry.get('relative', str(path)),
		}
		try:
			base = next((r for r in roots if path == r or r in path.resolve().parents), None)
			if base is None:
				raise ValueError(f'path outside the staging and library folders: {path}')
			target_rel = entry.get('target') or entry.get('relative', '')
			target = (base / target_rel).resolve()
			if target != base and base not in target.parents:
				raise ValueError(f'target escapes its folder: {target_rel}')
			audio = open_audio(path)
			before = upper_tags(audio)
			tags = {
				str(k).upper(): [str(x) for x in v] for k, v in (entry.get('tags') or {}).items()
			}
			changes = {k: v for k, v in tags.items() if before.get(k) != v}
			record.update(
				before={k: before.get(k, []) for k in changes},
				changes=changes,
				mode='apply' if apply else 'dry-run',
				target=target_rel,
			)
			if target != path.resolve() and target.exists():
				raise ValueError(f'target already exists: {target_rel}')
			if not apply:
				results.append(
					{**record, 'result': 'WOULD' if changes or target != path.resolve() else 'OK'}
				)
				continue
			if tags:
				for key, value in tags.items():
					audio[key] = value
				audio.save()
				after = upper_tags(open_audio(path))
				bad = {k: (v, after.get(k)) for k, v in tags.items() if after.get(k) != v}
				if bad:
					raise ValueError(f'read-back mismatch: {bad}')
			digest = _sha256(path)
			final = path
			if target != path.resolve():
				target.parent.mkdir(parents=True, exist_ok=True)
				shutil.move(str(path), str(target))
				final = target
			record.update(
				sha256=digest,
				verified=True,
				result='WROTE',
				final=str(final),
			)
			_journal(journal_path, record)
			results.append(record)
		except Exception as e:
			failures += 1
			record.update(result='FAIL', error=str(e))
			if apply:
				try:
					_journal(journal_path, record)
				except OSError:
					pass
			results.append(record)
	return {'results': results, 'failures': failures, 'applied': apply}
