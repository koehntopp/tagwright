"""Artwork acquisition: find cover candidates from several sources (ADR 0124).

The cover fields of the inspector let the owner upload or paste an image.
This module automates the search half: for an album it gathers candidates — Cover Art Archive front
and back through the album's MusicBrainz release, Discogs release images through its Discogs
release id, iTunes Search API fronts, Amazon storefront CD fronts, general web image
search (the configured SearXNG) fronts, and MusicHoarders/AlbumArtExchange results by artist and
title — dedupes them by content hash, and ranks them by size. Nothing is written: the caller
presents the candidates (score-sorted), the owner picks one per field, and the existing cover
upload/embed path applies it.
"""

import hashlib
import io
import json
import logging
import os
import re
import urllib.parse
import urllib.request
from pathlib import Path

from PIL import Image, UnidentifiedImageError

from pipeline import discogs as discogs_api
from pipeline import musicbrainz as mb_api
from pipeline.artwork import picture as make_picture
from pipeline.http import ApiError, RateLimitedApi
from pipeline.tagio import tag, upper_tags

log = logging.getLogger(__name__)

USER_AGENT = mb_api.USER_AGENT

# Cover-board searches (the two sites the cover field's manual search already links to).
boards = RateLimitedApi(
	name='Cover boards',
	base='',
	headers=lambda: {'User-Agent': USER_AGENT},
	interval=1.1,
	retries=2,
	backoff=5.0,
	retry_codes=(429, 503),
	retry_network=True,
)

MAX_IMAGE_BYTES = 25_000_000
MIN_COVER_SIDE = 300  # below this a 500px thumbnail is noise, not a cover candidate
CAA_SIZES = ('1200', '500')
ITUNES_SIZES = (
	'1200x1200bb.jpg',
	'600x600bb.jpg',
)  # artworkUrl100 suffixes; the CDN caps at 500-2000px
BROWSER_UA = (
	'Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 '
	'(KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1'
)
IMAGE_SEARCH_ENGINES = 'bing images,duckduckgo,brave.images,wikicommons.images'
IMAGE_SEARCH_LIMIT = 4
IMAGE_SEARCH_MIN_SIDE = 500


def _image_search_base() -> str:
	"""The general image-search endpoint, from the environment (the SearXNG bus alias).

	Disabled by default: an empty/unset value means the source contributes nothing rather
	than guessing a public search engine.  Deployments that want it set
	TAGWRIGHT_IMAGE_SEARCH_URL to e.g. http://searxng-search:8080/search.
	"""
	return os.environ.get('TAGWRIGHT_IMAGE_SEARCH_URL', '').strip().rstrip('/')


def _size_of(data: bytes) -> tuple[int, int]:
	try:
		with Image.open(io.BytesIO(data)) as im:
			return im.width, im.height
	except (OSError, UnidentifiedImageError, ValueError):
		return 0, 0


def _candidate(
	source: str, kind: str, url: str, data: bytes, seen: set[str], out: list[dict]
) -> dict | None:
	digest = hashlib.sha256(data).hexdigest()
	if digest in seen:
		return None
	seen.add(digest)
	w, h = _size_of(data)
	if not w or not h:
		return None
	cand = {
		'source': source,
		'kind': kind,
		'url': url,
		'sha256': digest,
		'w': w,
		'h': h,
		'bytes': len(data),
		'score': round(min(w, h) / 1000.0, 3),
	}
	out.append(cand)
	return cand


def _download(url: str, limit: int = MAX_IMAGE_BYTES) -> bytes:
	req = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
	with urllib.request.urlopen(req, timeout=30) as r:
		return r.read(limit + 1)


def _caa_candidates(release_id: str, seen: set[str], out: list[dict]) -> None:
	"""Cover Art Archive front/back for a MusicBrainz release: the 1200px image, falling back to 500px."""
	if not release_id:
		return
	for kind in ('front', 'back'):
		for size in CAA_SIZES:
			url = f'https://coverartarchive.org/release/{release_id}/{kind}-{size}'
			try:
				data = _download(url)
			except Exception as e:
				log.info('Cover Art Archive %s %s: %s', kind, size, e)
				continue
			if _candidate('coverartarchive', kind, url, data, seen, out):
				break


def _itunes_candidates(artist: str, album: str, seen: set[str], out: list[dict]) -> None:
	"""iTunes Search API album fronts: the best title/artist match, at 1200px (600px fallback).

	The API returns artworkUrl100; the same CDN path serves other sizes by rewriting the suffix,
	and 1200x1200bb is the largest that reliably exists (larger requests return the source size).
	"""
	term = urllib.parse.quote(f'{artist} {album}'.strip())
	url = f'https://itunes.apple.com/search?term={term}&country=US&entity=album&limit=10'
	try:
		doc = json.loads(_download(url, 2_000_000).decode('utf-8'))
	except Exception as e:
		log.info('iTunes search: %s', e)
		return
	results = doc.get('results') or []

	def score(r: dict) -> int:
		name = (r.get('collectionName') or '').casefold()
		who = (r.get('artistName') or '').casefold()
		return (3 if name == album.casefold() else 0) + (2 if who == artist.casefold() else 0)

	results.sort(key=score, reverse=True)
	for result in results[:2]:
		base = (result.get('artworkUrl100') or '').rsplit('/', 1)[0]
		if not base:
			continue
		for size in ITUNES_SIZES:
			img_url = f'{base}/{size}'
			try:
				data = _download(img_url)
			except Exception as e:
				log.info('iTunes artwork %s: %s', size, e)
				continue
			if _candidate('itunes', 'front', img_url, data, seen, out):
				break


_AMAZON_IMG_RE = re.compile(
	r'https://m\.media-amazon\.com/images/I/[A-Za-z0-9_-]+\._(?:AC_|SX|SY|SL)[^"\']*\.jpg'
)


def _amazon_image_url(url: str) -> str:
	"""The full-size form of an Amazon image URL: drop the _AC_SX… size modifiers (the _SX1600_ row)."""
	return re.sub(r'\._(AC_SX\d+_SY\d+_QL\d+|SX\d+|SY\d+|SL\d+)_', '._SX1600_', url)


def _amazon_candidates(artist: str, album: str, seen: set[str], out: list[dict]) -> None:
	"""Amazon storefront CD fronts: the server-rendered search page's product images, largest first.

	Amazon Music's own pages are a JS app with no server-rendered artwork, so the store search
	(amazon.de, which serves full HTML) is the source; the first result whose image also appears
	in a srcset at full size wins. Best-effort: a blocked or changed page simply yields nothing.
	"""
	query = urllib.parse.quote(f'{artist} "{album}" CD')
	url = f'https://www.amazon.de/s?k={query}'
	try:
		req = urllib.request.Request(
			url, headers={'User-Agent': BROWSER_UA, 'Accept-Language': 'en-US'}
		)
		with urllib.request.urlopen(req, timeout=30) as r:
			page = r.read(2_000_001).decode('utf-8', 'replace')
	except Exception as e:
		log.info('Amazon search: %s', e)
		return
	found: list[str] = []
	for m in _AMAZON_IMG_RE.finditer(page):
		full = _amazon_image_url(m.group(0))
		if full not in found:
			found.append(full)
	for img_url in found[:4]:
		try:
			data = _download(img_url)
		except Exception as e:
			log.info('Amazon image: %s', e)
			continue
		w, h = _size_of(data)
		if min(w, h) < MIN_COVER_SIDE:
			continue
		_candidate('amazon', 'front', img_url, data, seen, out)


def _image_search_candidates(artist: str, album: str, seen: set[str], out: list[dict]) -> None:
	"""General web image fronts from the configured SearXNG (ADR 0129).

	Searches images for "<artist> <album> album cover" (plus the album-only form when the
	artist is generic), keeps raster results from image engines, downloads the best few,
	and dedupes/ranks them like every other source.  No endpoint configured -> no candidates.
	"""
	base = _image_search_base()
	if not base:
		return
	queries = [f'"{artist}" "{album}" album cover', f'"{album}" album cover']
	for query in queries:
		params = urllib.parse.urlencode(
			{
				'q': query,
				'format': 'json',
				'categories': 'images',
				'engines': IMAGE_SEARCH_ENGINES,
				'pageno': 1,
			}
		)
		try:
			doc = json.loads(boards.get_bytes(f'{base}?{params}', 2_000_000).decode('utf-8'))
		except Exception as e:
			log.info('General image search: %s', e)
			return
		urls: list[str] = []
		for result in doc.get('results') or []:
			url = str(result.get('img_src') or result.get('thumbnail_src') or '').strip()
			fmt = str(result.get('img_format') or '')
			if url.lower().endswith(('.svg', '.gif', '.webp')) or fmt.casefold() in {
				'svg',
				'gif',
				'webp',
			}:
				continue
			if url and url not in urls:
				urls.append(url)
		added = 0
		for img_url in urls[: IMAGE_SEARCH_LIMIT * 2]:
			if added >= IMAGE_SEARCH_LIMIT:
				break
			try:
				data = _download(img_url)
			except Exception as e:
				log.info('General image search image: %s', e)
				continue
			w, h = _size_of(data)
			if min(w, h) < IMAGE_SEARCH_MIN_SIDE:
				continue
			if _candidate('image-search', 'front', img_url, data, seen, out):
				added += 1
		if added:
			return


def _discogs_candidates(release_id: str, seen: set[str], out: list[dict]) -> None:
	"""Discogs release images (primary = front, secondary = back/media), largest first."""
	if not release_id:
		return
	try:
		doc = discogs_api.get(f'/releases/{release_id}')
	except ApiError as e:
		log.info('Discogs release %s for artwork: %s', release_id, e.message)
		return
	images = sorted(
		doc.get('images') or [],
		key=lambda im: (im.get('width') or 0) * (im.get('height') or 0),
		reverse=True,
	)
	counts: dict[str, int] = {}
	for image in images:
		kind = 'front' if image.get('type') == 'primary' else 'back'
		counts[image.get('type', '')] = counts.get(image.get('type', ''), 0) + 1
		if counts[image.get('type', '')] > 2:
			continue
		url = image.get('uri') or image.get('resource_url') or ''
		if not url:
			continue
		try:
			data = discogs_api.image(url)
		except ApiError as e:
			log.info('Discogs image for artwork: %s', e.message)
			continue
		_candidate('discogs', kind, url, data, seen, out)


def _board_candidates(
	name: str,
	query_url: str,
	artist: str,
	album: str,
	extract: object,
	seen: set[str],
	out: list[dict],
) -> None:
	"""One cover-board search: fetch the search page, extract image URLs, download the first few."""
	params = urllib.parse.urlencode(
		{'artist': artist, 'album': album}
		if name == 'musichoarders'
		else {
			'q': f'{artist} {album}'.strip(),
			'fltr': 'ALL',
			'sort': 'SCORE',
			'status': '',
			'size': 'any',
		}
	)
	url = query_url + ('?' + params)
	try:
		page = boards.get_bytes(url, 2_000_000).decode('utf-8', 'replace')
	except (ApiError, UnicodeDecodeError) as e:
		log.info('Cover board %s: %s', name, e)
		return
	try:
		urls = extract(page)  # type: ignore[operator]
	except Exception as e:
		log.info('Cover board %s parse: %s', name, e)
		return
	for img_url in urls[:4]:
		try:
			data = _download(img_url)
		except Exception as e:
			log.info('Cover board image %s: %s', name, e)
			continue
		w, h = _size_of(data)
		if min(w, h) < MIN_COVER_SIDE:
			continue
		_candidate(name, 'front', img_url, data, seen, out)


def _musichoarders_urls(page: str) -> list[str]:
	import re

	return re.findall(r'(?:src|data-src)="([^"]+\.(?:jpg|jpeg|png)[^"]*)"', page, re.I)


def _albumart_urls(page: str) -> list[str]:
	import re

	return re.findall(r'(?:src|data-src)="([^"]+\.(?:jpg|jpeg|png)[^"]*)"', page, re.I)


def find_candidates(album: Path, files: list[Path], max_size: int) -> dict:
	"""Ranked artwork candidates for one album, from every source the album's tags can reach.

	Returns {candidates: [...], sources: [...]}; a candidate carries its source, kind (front/back),
	URL and pixel size. The bytes stay server-side until the owner picks (see fetch_candidate).
	"""
	first_tags = upper_tags(_open_first(files))
	artist = tag(first_tags, 'ALBUMARTIST', 'ARTIST')
	album_name = tag(first_tags, 'ALBUM')
	mbid = tag(first_tags, 'MUSICBRAINZ_ALBUMID', 'MUSICBRAINZ ALBUM ID').strip()
	discogs_id = tag(first_tags, 'DISCOGS_RELEASE_ID').strip()
	seen: set[str] = set()
	out: list[dict] = []
	sources: list[str] = []
	if mbid:
		before = len(out)
		_caa_candidates(mbid, seen, out)
		if len(out) > before:
			sources.append('coverartarchive')
	if discogs_id:
		before = len(out)
		_discogs_candidates(discogs_id, seen, out)
		if len(out) > before:
			sources.append('discogs')
	if artist and album_name:
		before = len(out)
		_itunes_candidates(artist, album_name, seen, out)
		if len(out) > before:
			sources.append('itunes')
		before = len(out)
		_amazon_candidates(artist, album_name, seen, out)
		if len(out) > before:
			sources.append('amazon')
		before = len(out)
		_image_search_candidates(artist, album_name, seen, out)
		if len(out) > before:
			sources.append('image-search')
		before = len(out)
		_board_candidates(
			'musichoarders',
			'https://covers.musichoarders.xyz/',
			artist,
			album_name,
			_musichoarders_urls,
			seen,
			out,
		)
		if len(out) > before:
			sources.append('musichoarders')
		before = len(out)
		_board_candidates(
			'albumartexchange',
			'https://albumartexchange.com/covers',
			artist,
			album_name,
			_albumart_urls,
			seen,
			out,
		)
		if len(out) > before:
			sources.append('albumartexchange')
	out.sort(key=lambda c: (c['score'], c['w'] * c['h']), reverse=True)
	return {'candidates': out, 'sources': sources, 'max_size': max_size}


def fetch_candidate(url: str, kind: str, max_size: int):
	"""Download one candidate URL and build its picture (front type 3, back type 4)."""
	data = _download(url)
	return make_picture(data, 3 if kind == 'front' else 4, max_size)


def _open_first(files: list[Path]):
	from pipeline.audio import open_audio

	return open_audio(files[0]) if files else None
