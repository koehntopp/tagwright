"""Ogg Vorbis and Ogg Opus files behind the `Audio` interface (ADR 0122, extending ADR 0058).

Both carry Vorbis comments like FLAC, so the tag surface is mutagen's own; the wrapper only
normalises the stream facts (Opus is always 48 kHz and mutagen reports no sample rate for it) and
the pictures, which live in `METADATA_BLOCK_PICTURE` comments.
"""

import base64
import binascii
import io
from pathlib import Path

from mutagen.flac import Picture
from mutagen.oggopus import OggOpus
from mutagen.oggvorbis import OggVorbis


class OggInfo:
	"""The stream facts the program reads (the same names as mutagen's FLAC info)."""

	def __init__(self, info, sample_rate: int = 48000) -> None:
		self.length = float(getattr(info, 'length', 0) or 0)
		self.channels = int(getattr(info, 'channels', 0) or 0)
		self.sample_rate = int(getattr(info, 'sample_rate', 0) or sample_rate)
		self.bitrate = int(getattr(info, 'bitrate', 0) or 0)
		self.bits_per_sample = int(getattr(info, 'bits_per_sample', 0) or 0)


def _picture_of(block: str) -> Picture | None:
	try:
		raw = base64.b64decode(block)
	except (binascii.Error, ValueError):
		return None
	pic = Picture()
	try:
		pic.load(io.BytesIO(raw))  # mutagen's Picture.load reads from a stream, not bytes
	except Exception:
		return None
	return pic


class OggAudio:
	"""An Ogg Vorbis/Opus file with the surface the program uses on a FLAC file."""

	def __init__(self, path: Path | str) -> None:
		self.filename = str(path)
		is_opus = self.filename.lower().endswith('.opus')
		self._ogg = OggOpus(self.filename) if is_opus else OggVorbis(self.filename)
		self.info = OggInfo(self._ogg.info)
		self.tags = self._ogg.tags

	def add_tags(self) -> None:
		if self._ogg.tags is None:
			self._ogg.add_tags()
		self.tags = self._ogg.tags

	def _view(self):
		if self.tags is None:
			raise ValueError('the file has no tag block: call add_tags() first')
		return self.tags

	def __getitem__(self, key: str) -> list[str]:
		return [str(x) for x in self._view()[key.lower()]]

	def __setitem__(self, key: str, value: str | list[str]) -> None:
		self._view()[key.lower()] = [value] if isinstance(value, str) else [str(x) for x in value]

	def __delitem__(self, key: str) -> None:
		del self._view()[key.lower()]

	def __contains__(self, key: object) -> bool:
		return self.tags is not None and isinstance(key, str) and key.lower() in self.tags

	@property
	def pictures(self) -> list[Picture]:
		if self.tags is None:
			return []
		out = []
		for block in self.tags.get('metadata_block_picture', []):
			pic = _picture_of(str(block))
			if pic is not None:
				out.append(pic)
		return out

	def clear_pictures(self) -> None:
		if self.tags is not None and 'metadata_block_picture' in self.tags:
			del self.tags['metadata_block_picture']

	def add_picture(self, pic: Picture) -> None:
		if self.tags is None:
			self.add_tags()
		block = base64.b64encode(pic.write()).decode('ascii')
		current = list(self.tags.get('metadata_block_picture', []))
		self.tags['metadata_block_picture'] = [*current, block]

	def save(self) -> None:
		self._ogg.save()
