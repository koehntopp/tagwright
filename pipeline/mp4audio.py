"""M4A/MP4 files behind the `Audio` interface (ADR 0122, extending ADR 0058/0059).

MP4 tags are iTunes atoms plus `----:com.apple.iTunes:` freeform entries. The view maps the usual
Vorbis-style keys onto atoms, track/disc numbers onto the `trkn`/`disk` tuples, and every other key
onto a freeform entry. MusicBrainz IDs use the Picard descriptions (`MusicBrainz Album Id`, ...) on
disk — what Picard writes and what music servers read — while the program sees the canonical keys.
Covers are the `covr` atom; a cover carries no type there, so it reads back as a front cover.
"""

import io
from collections.abc import Iterator, MutableMapping
from pathlib import Path

from mutagen.flac import Picture
from mutagen.mp4 import MP4, MP4Cover
from PIL import Image, UnidentifiedImageError

TEXT_ATOMS: dict[str, str] = {
	'TITLE': '\xa9nam',
	'ARTIST': '\xa9ART',
	'ALBUMARTIST': 'aART',
	'ALBUM': '\xa9alb',
	'DATE': '\xa9day',
	'GENRE': '\xa9gen',
	'COMPOSER': '\xa9wrt',
	'GROUPING': '\xa9grp',
	'COMMENT': '\xa9cmt',
	'ENCODER': '\xa9too',
	'LYRICS': '\xa9lyr',
	'TITLESORT': 'sonm',
	'ALBUMSORT': 'soal',
	'ARTISTSORT': 'soar',
	'ALBUMARTISTSORT': 'soaa',
}
ATOM_KEYS = {atom: key for key, atom in TEXT_ATOMS.items()}

# Canonical key -> freeform description for the MusicBrainz IDs (Picard spellings).
DESCRIPTIONS: dict[str, str] = {
	'MUSICBRAINZ_ALBUMID': 'MusicBrainz Album Id',
	'MUSICBRAINZ_ARTISTID': 'MusicBrainz Artist Id',
	'MUSICBRAINZ_ALBUMARTISTID': 'MusicBrainz Album Artist Id',
	'MUSICBRAINZ_RELEASEGROUPID': 'MusicBrainz Release Group Id',
	'MUSICBRAINZ_RELEASE_GROUPID': 'MusicBrainz Release Group Id',
	'MUSICBRAINZ_TRACKID': 'MusicBrainz Track Id',
	'MUSICBRAINZ_RELEASETRACKID': 'MusicBrainz Track Id',
}
# Freeform description (upper-cased) -> canonical key, including the beets/track spellings.
KEY_OF_DESCRIPTION = {desc.upper(): key for key, desc in DESCRIPTIONS.items()}
KEY_OF_DESCRIPTION['MUSICBRAINZ TRACKID'] = 'MUSICBRAINZ_RELEASETRACKID'

FREEFORM = '----:com.apple.iTunes:'


def _freeform_key(atom: str) -> str | None:
	if not atom.startswith(FREEFORM):
		return None
	desc = atom[len(FREEFORM) :]
	return KEY_OF_DESCRIPTION.get(desc.upper(), desc.upper())


class Mp4Info:
	"""The stream facts the program reads (the same names as mutagen's FLAC info)."""

	def __init__(self, info) -> None:
		self.length = float(getattr(info, 'length', 0) or 0)
		self.channels = int(getattr(info, 'channels', 0) or 0)
		self.sample_rate = int(getattr(info, 'sample_rate', 48000) or 48000)
		self.bitrate = int(getattr(info, 'bitrate', 0) or 0)
		self.bits_per_sample = int(getattr(info, 'bits_per_sample', 0) or 0)


class Mp4TagView(MutableMapping):
	"""Vorbis-style keys over an MP4 tag block."""

	def __init__(self, audio: Mp4Audio) -> None:
		self._audio = audio

	@property
	def _tags(self):
		return self._audio._mp4.tags

	def _desc(self, key: str) -> str:
		return DESCRIPTIONS.get(key, key)

	def _atom_of(self, key: str) -> str:
		return FREEFORM + self._desc(key)

	def get_list(self, key: str) -> list[str]:
		key = key.upper()
		tags = self._tags
		if tags is None:
			return []
		if key in ('TRACKNUMBER', 'TRACKTOTAL', 'DISCNUMBER', 'DISCTOTAL'):
			atom = 'trkn' if key.startswith('TRACK') else 'disk'
			values = tags.get(atom) or []
			if not values:
				return []
			number, total = values[0]
			got = number if key.endswith('NUMBER') else total
			return [str(got)] if got else []
		if key in TEXT_ATOMS:
			return [str(x) for x in tags.get(TEXT_ATOMS[key], [])]
		return [
			x.decode('utf-8', 'replace') if isinstance(x, bytes) else str(x)
			for x in tags.get(self._atom_of(key), [])
		]

	def __getitem__(self, key: str) -> list[str]:
		values = self.get_list(key)
		if not values:
			raise KeyError(key)
		return values

	def __setitem__(self, key: str, value: str | list[str]) -> None:
		key = key.upper()
		values = [value] if isinstance(value, str) else [str(x) for x in value]
		if self._tags is None:
			self._audio.add_tags()
		tags = self._tags
		if key in ('TRACKNUMBER', 'TRACKTOTAL', 'DISCNUMBER', 'DISCTOTAL'):
			atom = 'trkn' if key.startswith('TRACK') else 'disk'
			current = list((tags.get(atom) or [(0, 0)])[0])
			raw = values[0].split('/')[0] if values else ''
			try:
				number = int(raw)
			except ValueError:
				number = 0
			if key.endswith('TOTAL') and values and '/' not in values[0]:
				current[1] = number
			else:
				current[0] = number
				if values and '/' in values[0]:
					try:
						current[1] = int(values[0].split('/', 1)[1])
					except ValueError:
						pass
			if current == [0, 0]:
				tags.pop(atom, None)
			else:
				tags[atom] = [(current[0], current[1])]
		elif key in TEXT_ATOMS:
			if values:
				tags[TEXT_ATOMS[key]] = values
			else:
				tags.pop(TEXT_ATOMS[key], None)
		else:
			atom = self._atom_of(key)
			if values:
				tags[atom] = [v.encode('utf-8') for v in values]
			else:
				tags.pop(atom, None)

	def __delitem__(self, key: str) -> None:
		self[key] = []

	def __iter__(self) -> Iterator[str]:
		seen: list[str] = []
		tags = self._tags
		if not tags:
			return
		for atom in list(tags.keys()):
			if atom == 'covr':
				continue
			if atom in ('trkn', 'disk'):
				keys = (
					['TRACKNUMBER', 'TRACKTOTAL'] if atom == 'trkn' else ['DISCNUMBER', 'DISCTOTAL']
				)
			elif atom in ATOM_KEYS:
				keys = [ATOM_KEYS[atom]]
			else:
				key = _freeform_key(atom)
				keys = [key] if key else []
			for key in keys:
				if key.lower() not in seen and self.get_list(key):
					seen.append(key.lower())
					yield key.lower()

	def __len__(self) -> int:
		return sum(1 for _ in self)


def _cover_of(cover: MP4Cover) -> Picture:
	pic = Picture()
	pic.type = 3
	pic.mime = 'image/png' if cover.imageformat == MP4Cover.FORMAT_PNG else 'image/jpeg'
	pic.data = bytes(cover)
	try:
		with Image.open(io.BytesIO(pic.data)) as im:
			pic.width, pic.height = im.size
			pic.depth = {'1': 1, 'L': 8, 'P': 8, 'RGB': 24, 'RGBA': 32, 'CMYK': 32}.get(im.mode, 24)
	except UnidentifiedImageError, OSError:
		pass
	return pic


class Mp4Audio:
	"""An M4A/MP4 file with the surface the program uses on a FLAC file."""

	def __init__(self, path: Path | str) -> None:
		self.filename = str(path)
		self._mp4 = MP4(self.filename)
		self.info = Mp4Info(self._mp4.info)
		self.tags: Mp4TagView | None = Mp4TagView(self) if self._mp4.tags is not None else None

	def add_tags(self) -> None:
		if self._mp4.tags is None:
			self._mp4.add_tags()
		self.tags = Mp4TagView(self)

	def _view(self) -> Mp4TagView:
		if self.tags is None:
			raise ValueError('the file has no tag block: call add_tags() first')
		return self.tags

	def __getitem__(self, key: str) -> list[str]:
		return self._view()[key]

	def __setitem__(self, key: str, value: str | list[str]) -> None:
		self._view()[key] = value

	def __delitem__(self, key: str) -> None:
		del self._view()[key]

	def __contains__(self, key: object) -> bool:
		return self.tags is not None and isinstance(key, str) and bool(self.get_list(key))

	def get_list(self, key: str) -> list[str]:
		return self._view().get_list(key) if self.tags is not None else []

	@property
	def pictures(self) -> list[Picture]:
		if self._mp4.tags is None:
			return []
		return [_cover_of(c) for c in self._mp4.tags.get('covr', [])]

	def clear_pictures(self) -> None:
		if self._mp4.tags is not None:
			self._mp4.tags.pop('covr', None)

	def add_picture(self, pic: Picture) -> None:
		if self._mp4.tags is None:
			self.add_tags()
		cover = MP4Cover(
			pic.data,
			imageformat=MP4Cover.FORMAT_PNG if 'png' in pic.mime else MP4Cover.FORMAT_JPEG,
		)
		self._mp4.tags['covr'] = [*self._mp4.tags.get('covr', []), cover]

	def save(self) -> None:
		self._mp4.save()
