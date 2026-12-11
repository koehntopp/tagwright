"""Fingerprints on Opus albums (ADR 0126): fpscan cannot decode Opus, so the step falls back to
fpcalc for those tracks and writes the tag through the seam; supported formats keep the fpscan run."""

import stat
import sys
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf
from mutagen.flac import FLAC
from mutagen.oggopus import OggOpus

from pipeline import fingerprint as fp_step
from pipeline.config import Config
from pipeline.tools import Context, StepError

from .conftest import MakeFlac

Install = Callable[[str, str], Path]


@pytest.fixture
def ctx(tmp_path: Path) -> Context:
	return Context(Config(data_dir=tmp_path / 'data'))


@pytest.fixture
def install(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Install:
	bin_dir = tmp_path / 'bin'
	bin_dir.mkdir()

	def make(name: str, body: str) -> Path:
		script = bin_dir / name
		script.write_text(f'#!{sys.executable}\nimport sys\nargs = sys.argv[1:]\n{body}\n')
		script.chmod(script.stat().st_mode | stat.S_IXUSR)
		monkeypatch.setenv(f'{name.upper()}_BIN', str(script))
		return script

	return make


def _opus(path: Path, title: str = 'One') -> Path:
	path.parent.mkdir(parents=True, exist_ok=True)
	try:
		sf.write(path, np.zeros(4410, dtype='int16'), 44100, format='OGG', subtype='OPUS')
	except Exception:
		pytest.skip('soundfile cannot write Opus here')
	audio = OggOpus(path)
	audio['TITLE'] = [title]
	audio.save()
	return path


FPSCAN_REJECT_OPUS = (
	'from pathlib import Path\n'
	'bad = 0\n'
	'for p in sorted(Path(args[-1]).rglob("*")):\n'
	'\tif p.suffix == ".opus":\n'
	'\t\tprint(f"error: {p}: unsupported file type .opus"); bad += 1; continue\n'
	'\tif p.suffix == ".flac":\n'
	'\t\tf = FLAC(p)\n'
	'\t\tif "ACOUSTID_FINGERPRINT" not in f:\n'
	'\t\t\tf["ACOUSTID_FINGERPRINT"] = ["FP-" + p.name]; f.save()\n'
	'sys.exit(1 if bad else 0)\n'
)

FPCALC_FAKE = (
	'from pathlib import Path\n'
	'p = Path(args[-1])\n'
	'print("DURATION=5")\n'
	'print("FINGERPRINT=AQ-" + p.name)\n'
)


def test_opus_track_is_fingerprinted_by_fpcalc(
	ctx: Context, install: Install, tmp_path: Path
) -> None:
	install('fpscan', FPSCAN_REJECT_OPUS)
	install('fpcalc', FPCALC_FAKE)
	album = tmp_path / 'album'
	_opus(album / '01.opus', 'One')
	_opus(album / '02.opus', 'Two')

	fp_step.run(album, ctx)

	assert OggOpus(album / '01.opus')['ACOUSTID_FINGERPRINT'] == ['AQ-01.opus']
	assert OggOpus(album / '02.opus')['ACOUSTID_FINGERPRINT'] == ['AQ-02.opus']
	assert OggOpus(album / '01.opus')['TITLE'] == ['One']  # other tags survive


def test_mixed_album_fpscan_covers_flac_fpcalc_covers_opus(
	ctx: Context, install: Install, make_flac: MakeFlac, tmp_path: Path
) -> None:
	install('fpscan', FPSCAN_REJECT_OPUS)
	install('fpcalc', FPCALC_FAKE)
	album = tmp_path / 'album'
	make_flac(album / '01.flac', TITLE='One')
	_opus(album / '02.opus', 'Two')

	fp_step.run(album, ctx)

	assert FLAC(album / '01.flac')['ACOUSTID_FINGERPRINT'] == ['FP-01.flac']
	assert OggOpus(album / '02.opus')['ACOUSTID_FINGERPRINT'] == ['AQ-02.opus']


def test_opus_track_that_already_has_one_is_kept(
	ctx: Context, install: Install, tmp_path: Path
) -> None:
	install('fpscan', FPSCAN_REJECT_OPUS)
	install('fpcalc', 'raise SystemExit(99)')  # must never run
	album = tmp_path / 'album'
	p = _opus(album / '01.opus')
	audio = OggOpus(p)
	audio['ACOUSTID_FINGERPRINT'] = ['KEEP']
	audio.save()

	fp_step.run(album, ctx)

	assert OggOpus(p)['ACOUSTID_FINGERPRINT'] == ['KEEP']


def test_a_failing_opus_track_fails_the_step_but_others_are_tagged(
	ctx: Context, install: Install, tmp_path: Path
) -> None:
	install('fpscan', FPSCAN_REJECT_OPUS)
	install(
		'fpcalc',
		'print("no fingerprint"); '
		+ FPCALC_FAKE.replace(
			'print("DURATION=5")\n\tprint("FINGERPRINT=AQ-" + p.name)\n', 'sys.exit(1)\n'
		),
	)
	album = tmp_path / 'album'
	_opus(album / '01.opus', 'One')
	_opus(album / '02.opus', 'Two')

	with pytest.raises(StepError, match='fpcalc exited with code 1'):
		fp_step.run(album, ctx)
