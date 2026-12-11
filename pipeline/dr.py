"""Step 1, dynamic range: the `drcalc` binary writes DYNAMIC_RANGE and ALBUM_DR (ADR 0036, 0006).

drcalc (https://github.com/koehntopp/drcalc) is a Rust port of drmeter. It analyses the tracks in parallel,
takes everything below the album folder as one album (`--album overall`, ADR 0076: ALBUM_DR is the mean over all
discs, whatever the disc folders are called), and leaves other
tags, ReplayGain values and pictures alone. It recomputes every track; the result is deterministic.

drcalc cannot decode Opus. An album with Opus tracks therefore goes through ffmpeg: each track is transcoded
to a temporary WAV (one at a time — an album of WAVs exceeds the 64M /tmp tmpfs), measured by drcalc in
report mode (JSON), and the tags are written with mutagen — track values per file, the album value as
`round(mean(rounded track DRs))` over every measured track, exactly drcalc's own rule, so a mixed
FLAC+Opus album gets one consistent ALBUM_DR. A FLAC-only album never takes this path and keeps the direct
`--write-tags` run.
"""

import json
import logging
import tempfile
from pathlib import Path

from mutagen import MutagenError

from pipeline.audio import open_audio
from pipeline.layout import flacs
from pipeline.tools import Context, StepError, tail, tool

log = logging.getLogger(__name__)


def _album_dr(track_values: list[int]) -> int | None:
	"""drcalc's album value: the mean of the rounded track DRs, rounded ties-to-even; 0 is never a value."""
	values = [v for v in track_values if v]
	return round(sum(values) / len(values)) if values else None


def _write_dr(path: Path, track_dr: int | None, album_dr: int | None) -> None:
	"""Write DYNAMIC_RANGE / ALBUM_DR into one file through the audio seam (Vorbis keys, MP4 freeform,
	ID3 TXXX — open_audio maps them); a 0/None value means drcalc wrote nothing for that track."""
	if not track_dr and not album_dr:
		return
	audio = open_audio(path)
	if audio.tags is None:
		audio.add_tags()
	if track_dr:
		audio['DYNAMIC_RANGE'] = [f'{track_dr:02d}']
	if album_dr:
		audio['ALBUM_DR'] = [f'{album_dr:02d}']
	audio.save()


def _measure_one(scratch: Path, src: Path, index: int, ctx: Context) -> int:
	"""Transcode one track to a scratch WAV, measure it, and delete the WAV.

	One track at a time on purpose: a whole album transcoded at once is hundreds of MB, past the
	64M /tmp tmpfs (a single 5-minute track is ~60MB and fits)."""
	dst = scratch / f'track-{index:03d}.wav'
	try:
		ctx.check()
		r = ctx.run(
			[tool('ffmpeg'), '-y', '-v', 'error', '-i', str(src), '-c:a', 'pcm_s16le', str(dst)]
		)
		if r.returncode != 0:
			raise StepError(f'opus decode failed for {src.name}: {tail(r.stdout)}')
		measure = ctx.run([tool('drcalc'), '-f', 'json', str(dst)])
		if measure.returncode != 0:
			raise StepError(f'drcalc exited with code {measure.returncode}: {tail(measure.stdout)}')
		try:
			report = json.loads(measure.stdout)
			value = report[0]['tracks'][0].get('dr') if report else None
		except (ValueError, KeyError, IndexError, TypeError) as e:
			raise StepError(f'drcalc JSON report unreadable: {tail(measure.stdout)}') from e
		return int(value) if value else 0
	finally:
		dst.unlink(missing_ok=True)


def _measure_opus(album: Path, files: list[Path], ctx: Context) -> list[tuple[Path, int]]:
	"""Measure the album's Opus tracks one at a time, returning [(opus path, rounded track DR)]
	for the ones drcalc could measure."""
	opus = [f for f in files if f.suffix.lower() == '.opus']
	if not opus:
		return []
	results: list[tuple[Path, int]] = []
	with tempfile.TemporaryDirectory(prefix='tagwright-dr-') as scratch:
		dir_ = Path(scratch)
		for i, src in enumerate(opus):
			value = _measure_one(dir_, src, i, ctx)
			if value:
				results.append((src, value))
	return results


def run(album: Path, ctx: Context) -> None:
	"""Write the DR tags of an album. A track that cannot be measured (shorter than 12 s) makes drcalc exit
	with 1 after it has tagged the others; that is an error for the step, not a reason to lose the others.
	Opus tracks (which drcalc cannot decode) are measured over an ffmpeg transcode and tagged here instead;
	the album value covers every measured track, drcalc-written and transcoded alike."""
	log.info('Starting dynamic range calculation in %s', album)
	files = flacs(album)
	has_opus = any(f.suffix.lower() == '.opus' for f in files)
	if not has_opus:
		result = ctx.run(
			[tool('drcalc'), '--write-tags', '--quiet', '--album', 'overall', str(album)]
		)
		if result.returncode != 0:
			raise StepError(f'drcalc exited with code {result.returncode}: {tail(result.stdout)}')
		log.info('Dynamic range done for %s', album.name)
		return

	# Mixed or Opus album: measure everything in report mode, write through the seam once.
	measured: dict[Path, int] = {}
	failures: list[str] = []
	others = [f for f in files if f.suffix.lower() != '.opus']
	if others:
		result = ctx.run([tool('drcalc'), '-f', 'json', '--album', 'overall', str(album)])
		if result.returncode == 0:
			try:
				for entry in json.loads(result.stdout):
					for track in entry.get('tracks') or []:
						if track.get('dr'):
							measured[Path(track['filename'])] = int(track['dr'])
			except (ValueError, KeyError, TypeError):
				pass
		else:
			failures.append(f'drcalc exited with code {result.returncode}: {tail(result.stdout)}')
	# Anything not read back from a drcalc report (Opus, and tracks in a failed report) falls to transcode.
	remaining = [f for f in files if f not in measured]
	if remaining:
		try:
			for path, value in _measure_opus(album, remaining, ctx):
				measured[path] = value
		except StepError as e:
			failures.append(str(e))
	album_dr = _album_dr(list(measured.values()))
	written = 0
	for path in files:
		ctx.check()
		try:
			_write_dr(path, measured.get(path), album_dr)
			if path in measured:
				written += 1
		except (MutagenError, OSError, ValueError) as e:
			log.warning('DR tag write failed for %s: %s', path, e)
			failures.append(f'{path.name}: {e}')
	log.info('Dynamic range done for %s (%d tracks measured)', album.name, written)
	if failures:
		raise StepError('dynamic range incomplete: ' + '; '.join(failures))
