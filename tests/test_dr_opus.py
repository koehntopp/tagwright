"""DR on Opus albums (ADR 0125): drcalc cannot decode Opus, so the step transcodes to WAV,
measures with drcalc's JSON report, and writes the tags through the seam."""

import stat
import sys
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf
from mutagen.oggopus import OggOpus

from pipeline import dr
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


def test_album_dr_is_the_mean_of_rounded_track_values() -> None:
	assert dr._album_dr([9, 12]) == 10  # 10.5 ties to even (Python round, as drcalc)
	assert dr._album_dr([10, 11]) == 10
	assert dr._album_dr([0, 0]) is None
	assert dr._album_dr([]) is None


def test_opus_album_gets_track_and_album_dr(
	ctx: Context, install: Install, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
	# One track at a time (ADR 0125): ffmpeg writes the wav, drcalc measures that one file,
	# and the wav must be gone before the next track (the 64M /tmp tmpfs cannot hold an album).
	install(
		'ffmpeg',
		f'open({str(tmp_path / "ffmpeg.log")!r}, "a").write(args[-1] + "\\n"); '
		'from pathlib import Path; Path(args[-1]).write_bytes(b"wav")',
	)
	install(
		'drcalc',
		'import json\n'
		f'seen = open({str(tmp_path / "ffmpeg.log")!r}).read().splitlines()\n'
		'value = 9 if seen[-1].endswith("track-000.wav") else 12\n'
		'print(json.dumps([{"path": args[-1], "dr": 10, "tracks": [{"filename": args[-1], "dr": value}]}]))\n',
	)
	album = tmp_path / 'album'
	_opus(album / '01.opus', 'One')
	_opus(album / '02.opus', 'Two')

	dr.run(album, ctx)

	tags1 = OggOpus(album / '01.opus').tags
	tags2 = OggOpus(album / '02.opus').tags
	assert tags1['DYNAMIC_RANGE'] == ['09'] and tags1['ALBUM_DR'] == ['10']
	assert tags2['DYNAMIC_RANGE'] == ['12'] and tags2['ALBUM_DR'] == ['10']
	assert tags1['TITLE'] == ['One']  # other tags survive
	assert not list(tmp_path.rglob('track-*.wav'))  # scratch wavs are deleted per track


def test_flac_only_album_keeps_the_direct_drcalc_call(
	ctx: Context, install: Install, make_flac: MakeFlac, tmp_path: Path
) -> None:
	install('drcalc', f'open({str(tmp_path / "args")!r}, "w").write(" ".join(args))')
	album = tmp_path / 'album'
	make_flac(album / '01.flac', TITLE='One')
	dr.run(album, ctx)
	assert (tmp_path / 'args').read_text() == f'--write-tags --quiet --album overall {album}'


def test_missing_ffmpeg_is_a_step_error(
	ctx: Context, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
	monkeypatch.delenv('FFMPEG_BIN', raising=False)
	monkeypatch.setenv('PATH', '')
	album = tmp_path / 'album'
	_opus(album / '01.opus')
	with pytest.raises(StepError, match='ffmpeg is not installed'):
		dr.run(album, ctx)
