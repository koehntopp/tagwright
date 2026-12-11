"""Step 3, AcoustID fingerprints: the `fpscan` binary writes ACOUSTID_FINGERPRINT (ADR 0075, 0036, 0006).

fpscan (https://github.com/koehntopp/fpscan) decodes, fingerprints (the first 120 s, which is what AcoustID matches on)
and tags in one process, in parallel. It skips files that already carry a fingerprint (either spelling), keeps other
tags, ReplayGain values and pictures, and reads and writes a file's tags in one step right before saving, so tags
written meanwhile are not lost (ADR 0032).

fpscan cannot decode Opus, so an album that contains Opus tracks splits the step (ADR 0126):
fpscan keeps the album-wide `--write-tags` run for every other format, and each Opus track that still lacks a
fingerprint is fingerprinted with `fpcalc -length 120` and tagged through the audio seam. Both fingerprint the
first 120 seconds; fpcalc's bits differ from fpscan's by well under a percent, inside AcoustID's tolerance
(ADR 0075), and identification already reads either spelling.
"""

import logging
from pathlib import Path

from mutagen import MutagenError

from pipeline.audio import open_audio
from pipeline.layout import flacs
from pipeline.tagio import upper_tags
from pipeline.tools import Context, StepError, tail, tool

log = logging.getLogger(__name__)

FINGERPRINT_KEYS = ('ACOUSTID_FINGERPRINT', 'ACOUSTID FINGERPRINT')


def _has_fingerprint(path: Path) -> bool:
	"""Whether the file already carries a fingerprint, in either spelling (fpscan's own rule)."""
	tags = upper_tags(open_audio(path))
	return any(tags.get(key) for key in FINGERPRINT_KEYS)


def _fpcalc_fingerprint(path: Path, ctx: Context) -> str:
	"""The fingerprint of one file from `fpcalc -length 120` (the first 120 s, what AcoustID matches on)."""
	result = ctx.run([tool('fpcalc'), '-length', '120', str(path)])
	if result.returncode != 0:
		raise StepError(f'fpcalc exited with code {result.returncode}: {tail(result.stdout)}')
	for line in result.stdout.splitlines():
		if line.startswith('FINGERPRINT='):
			return line.split('=', 1)[1].strip()
	raise StepError(f'fpcalc reported no fingerprint for {path.name}')


def _tag_opus(path: Path, fingerprint: str) -> None:
	"""Write one fingerprint through the seam; other tags and pictures are untouched."""
	audio = open_audio(path)
	if audio.tags is None:
		audio.add_tags()
	audio['ACOUSTID_FINGERPRINT'] = [fingerprint]
	audio.save()


def _tag_opus_tracks(album: Path, ctx: Context) -> list[str]:
	"""Fingerprint every Opus track of the album that lacks one; returns the failures, one line each."""
	failures: list[str] = []
	for path in flacs(album):
		if path.suffix.lower() != '.opus':
			continue
		ctx.check()
		try:
			if _has_fingerprint(path):
				continue
			_tag_opus(path, _fpcalc_fingerprint(path, ctx))
		except StepError as e:
			failures.append(f'{path.name}: {e}')
		except (MutagenError, OSError, ValueError) as e:
			failures.append(f'{path.name}: {e}')
	return failures


def run(album: Path, ctx: Context) -> None:
	"""Write the fingerprints an album lacks. A file that cannot be fingerprinted makes fpscan exit with 1 after it
	has tagged the others; that is an error for the step, not a reason to lose the others. On a mixed album the
	Opus tracks are fingerprinted separately (fpcalc) after the fpscan run, and any failure there fails the step
	the same way."""
	log.info('Starting AcoustID fingerprint generation in %s', album)
	result = ctx.run([tool('fpscan'), '--write-tags', '--quiet', str(album)])
	failures: list[str] = []
	if result.returncode != 0:
		# An album that is all-Opus makes fpscan exit 1 having tagged nothing we can use; the fpcalc pass
		# below covers it, so only a failure that leaves untagged non-Opus tracks behind is an error here.
		untagged = [
			f for f in flacs(album) if f.suffix.lower() != '.opus' and not _has_fingerprint(f)
		]
		if untagged:
			failures.append(f'fpscan exited with code {result.returncode}: {tail(result.stdout)}')
	failures += _tag_opus_tracks(album, ctx)
	if failures:
		raise StepError('; '.join(failures))
	log.info('AcoustID fingerprints done for %s', album.name)
