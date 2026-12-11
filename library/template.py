"""The path template: which tags make up the folders and the file name (ADR 0037, 0010).

A template has folder levels (each a list of chips), an optional disc folder that exists only for multi-disc
albums, and the file name. A chip is a tag with a format, or literal text. The default reproduces the layout of
the discogs `bliss.py`: `<album artist>/<album [version]>[/Disc <n>]/<disc>_<track>_<title>.flac`.
Tag values go through `pipeline.naming.clean()`, so names stay exactly what existing libraries were built with.
An empty tag never gets a placeholder in a file name or the disc folder: the file is "unplaced"
until the tag is set (ADR 0010). Folder levels are the exception (ADR 0138): an empty folder tag
contributes "Unknown", optional side-by-side tags act as a fallback chain, and a folder level
never renders empty.
"""

import re
from dataclasses import dataclass, field

from pipeline.naming import clean

# The tags a template may use and the index keeps. ALBUM_VERSION is the bliss rule: ALBUM plus VERSION unless the
# album already contains it.
PALETTE: dict[str, str] = {
	'ALBUMARTIST': 'Album artist',
	'ARTIST': 'Artist',
	'ALBUMARTISTSORT': 'Sort album artist',
	'ARTISTINITIAL': 'Artist initial',
	'ALBUM': 'Album',
	'VERSION': 'Version',
	'ALBUM_VERSION': 'Album + version',
	'ALBUM_EDITION': 'Edition',
	'ALBUM_FORMAT': 'Format',
	'CATALOGNUMBER': 'Catalog #',
	'DATE': 'Year',
	'ORIGINALDATE': 'Original year',
	'DISCNUMBER': 'Disc',
	'TRACKNUMBER': 'Track',
	'TITLE': 'Title',
	'DISCSUBTITLE': 'Disc subtitle',
}
# What the index stores per file: the palette (without the composites, which `_value` computes) and
# what multi-disc detection reads.
INDEXED_TAGS = (
	*(k for k in PALETTE if k not in ('ALBUM_VERSION', 'ARTISTINITIAL')),
	'DISCTOTAL',
	'TOTALDISCS',
)
FORMATS = (
	'text',
	'num',
	'int',
	'year',
)  # cleaned text; part before '/', zero-padded; leading integer; first 4 chars
MAX_LEVELS = 4
FORBIDDEN_LITERAL = re.compile(r'[/\\:*?"<>|\x00-\x1f]')
DEFAULT_SEPARATOR = '_'  # between adjacent tag values and inside them (ADR 0139)


def separator_ok(s: object) -> bool:
	"""A usable value separator: 1-3 characters, none of them path-forbidden (a space is allowed)."""
	return isinstance(s, str) and 1 <= len(s) <= 3 and not FORBIDDEN_LITERAL.search(s)


class MissingTag(Exception):
	"""A chip's tag is empty; `tag` says which."""

	def __init__(self, tag: str) -> None:
		super().__init__(tag)
		self.tag = tag


@dataclass(frozen=True)
class Chip:
	tag: str = ''  # a PALETTE key; empty for a literal
	text: str = ''  # the literal, when tag is empty
	fmt: str = 'text'
	pad: int = 0  # zero padding for fmt 'num'
	fallback: str = ''  # another PALETTE key used when the tag is empty (off by default, ADR 0010)
	optional: bool = (
		False  # part of an optional run: a fallback chain, first resolving tag wins (ADR 0138)
	)

	def to_dict(self) -> dict:
		if not self.tag:
			d: dict = {'text': self.text}
			if self.optional:
				d['optional'] = True
			return d
		d = {'tag': self.tag, 'fmt': self.fmt}
		if self.pad:
			d['pad'] = self.pad
		if self.fallback:
			d['fallback'] = self.fallback
		if self.optional:
			d['optional'] = True
		return d

	@staticmethod
	def from_dict(d: dict) -> Chip:
		return Chip(
			tag=str(d.get('tag', '')),
			text=str(d.get('text', '')),
			fmt=str(d.get('fmt', 'text')),
			pad=int(d.get('pad', 0) or 0),
			fallback=str(d.get('fallback', '')),
			optional=bool(d.get('optional', False)),
		)


type Level = tuple[Chip, ...]


@dataclass(frozen=True)
class Template:
	folders: tuple[Level, ...]
	filename: Level
	disc_folder: Level | None = None  # only for albums that span several discs

	def to_dict(self) -> dict:
		return {
			'folders': [[c.to_dict() for c in level] for level in self.folders],
			'disc_folder': None
			if self.disc_folder is None
			else [c.to_dict() for c in self.disc_folder],
			'filename': [c.to_dict() for c in self.filename],
		}

	@staticmethod
	def from_dict(d: dict) -> Template:
		def level(raw: list) -> Level:
			return tuple(Chip.from_dict(c) for c in raw)

		disc = d.get('disc_folder')
		return Template(
			folders=tuple(level(x) for x in d.get('folders', [])),
			filename=level(d.get('filename', [])),
			disc_folder=None if disc is None else level(disc),
		)


def default() -> Template:
	"""The bliss layout (without the ARTIST fallback bliss has: ADR 0010 forbids it)."""
	return Template(
		folders=((Chip('ALBUMARTIST'),), (Chip('ALBUM_VERSION'),)),
		disc_folder=(Chip(text='Disc '), Chip('DISCNUMBER', fmt='int')),
		filename=(
			Chip('DISCNUMBER', fmt='num', pad=2),
			Chip(text='_'),
			Chip('TRACKNUMBER', fmt='num', pad=2),
			Chip(text='_'),
			Chip('TITLE'),
		),
	)


def validate(t: Template) -> tuple[list[str], list[str]]:
	"""(errors, warnings). Errors make the template unusable; warnings are shown but allowed."""
	errors: list[str] = []
	warnings: list[str] = []
	levels = [(f'folder level {i + 1}', lv) for i, lv in enumerate(t.folders)]
	if t.disc_folder is not None:
		levels.append(('disc folder', t.disc_folder))
	levels.append(('file name', t.filename))
	if not t.folders:
		errors.append('at least one folder level is needed')
	if len(t.folders) > MAX_LEVELS:
		errors.append(f'at most {MAX_LEVELS} folder levels')
	for name, level in levels:
		if not level:
			errors.append(f'{name} is empty')
		seen_in_row: set[str] = set()
		for c in level:
			if c.tag:
				if (
					c.tag in seen_in_row
				):  # reuse across boxes is fine; twice in one box is not (ADR 0137)
					errors.append(f'{name}: {c.tag} is used twice in this row')
				seen_in_row.add(c.tag)
				if c.tag not in PALETTE:
					errors.append(f'{name}: unknown tag {c.tag}')
				if c.fallback and c.fallback not in PALETTE:
					errors.append(f'{name}: unknown fallback tag {c.fallback}')
				if c.fmt not in FORMATS:
					errors.append(f'{name}: unknown format {c.fmt}')
				if not 0 <= c.pad <= 6:
					errors.append(f'{name}: padding must be 0 to 6')
			elif not c.text or FORBIDDEN_LITERAL.search(c.text):
				errors.append(f'{name}: text must be non-empty without / \\ : * ? " < > |')
		if level and not any(c.tag for c in level):
			errors.append(f'{name} needs at least one tag')
		if any(run[0].optional and not any(c.tag for c in run) for run in _optional_runs(level)):
			warnings.append(f'{name}: an optional group without a tag always prints')
	tags = {c.tag for c in t.filename}
	if 'TITLE' not in tags:
		warnings.append('the file name has no title: names are less readable')
	if not ({'TRACKNUMBER', 'TITLE'} <= tags):
		warnings.append(
			'without track and title in the file name, tracks of one album can get the same name'
		)
	if 'DISCNUMBER' not in tags and t.disc_folder is None:
		warnings.append(
			'without a disc number in the file name or a disc folder, multi-disc albums collide'
		)
	return errors, warnings


def _leading(value: str) -> str:
	m = re.match(r'\s*(\d+)', value)
	return m.group(1) if m else ''


def _value(tags: dict[str, str], tag: str) -> str:
	if tag == 'ALBUM_VERSION':
		album, version = tags.get('ALBUM', ''), tags.get('VERSION', '')
		return f'{album} {version}' if album and version and version not in album else album
	if tag == 'ARTISTINITIAL':
		base = re.sub(r'^the\s+', '', tags.get('ALBUMARTIST', '').strip(), flags=re.I)
		return base[0].upper() if base else ''
	return tags.get(tag, '')


def _formatted(c: Chip, tags: dict[str, str], separator: str = DEFAULT_SEPARATOR) -> str | None:
	"""One chip's text, or None when its tag has no value in a usable format (the caller decides
	whether that is an error or, for an optional group, a dropped group). Cleaned values have
	their word joins rendered with `separator` instead of clean()'s `_` (ADR 0139)."""
	if not c.tag:
		return c.text
	raw = _value(tags, c.tag).strip() or (_value(tags, c.fallback).strip() if c.fallback else '')
	if not raw:
		return None
	if c.fmt == 'num':
		return raw.split('/')[0].zfill(c.pad)
	if c.fmt == 'int':
		n = _leading(raw)
		return str(int(n)) if n else None
	if c.fmt == 'year':
		return clean(raw[:4]).replace('_', separator)
	return clean(raw).replace('_', separator)


def _optional_runs(level: Level) -> list[list[Chip]]:
	"""The level split at its optional runs: an optional chip starts a run, and the run absorbs
	following optional chips and literal text (text after an optional belongs to it, ADR 0141).
	Every other chip is a run of one."""
	runs: list[list[Chip]] = []
	i = 0
	while i < len(level):
		if level[i].optional:
			run = [level[i]]
			i += 1
			while i < len(level) and (level[i].optional or not level[i].tag):
				run.append(level[i])
				i += 1
			runs.append(run)
		else:
			runs.append([level[i]])
			i += 1
	return runs


def _unit_trailing_literal(unit: list[tuple[Chip, str | None]]) -> bool:
	"""Whether a literal follows the unit's tag — text between two optional tags (ADR 0141)."""
	seen_tag = False
	for c, _v in unit:
		if c.tag:
			seen_tag = True
		elif seen_tag:
			return True
	return False


def render_level(
	level: Level, tags: dict[str, str], folder: bool = False, separator: str = DEFAULT_SEPARATOR
) -> str:
	"""One path component (or file name stem). Raises MissingTag when a required chip's tag is
	empty — except in a folder level (folder=True), where an empty tag contributes "Unknown" in
	place (ADR 0138), and except when a later optional tag in the row resolves: then the empty
	required chip is treated as optional and skipped (ADR 0140). An optional run is units of a
	tag plus following text, each printing only when its tag resolves; units whose tags stand
	side by side with no text between them chain as fallbacks (first resolving unit wins), text
	between them breaks the chain (ADR 0141), and a run of literals only always prints. Two tag
	values rendered side by side with no literal between them are joined with `separator`
	(ADR 0139)."""
	out: list[str] = []
	last_tag = False

	def emit(v: str | None, is_tag: bool) -> None:
		nonlocal last_tag
		if not v:
			return
		if is_tag and last_tag:
			out.append(separator)
		out.append(v)
		last_tag = is_tag

	values_all = [_formatted(c, tags, separator) for c in level]
	# later_ok[i]: an optional tag after chip i resolves (so an empty required chip i is skipped)
	later_ok = [False] * len(level)
	acc = False
	for i in range(len(level) - 1, -1, -1):
		later_ok[i] = acc
		if level[i].optional and level[i].tag and values_all[i]:
			acc = True
	idx = 0
	for run in _optional_runs(level):
		if not run[0].optional:
			c = run[0]
			v = values_all[idx]
			skip = not v and later_ok[idx]
			idx += 1
			if skip:
				continue  # treated as optional: a later optional tag in this row has a value
			if v is None or (folder and not v):
				if not folder:
					raise MissingTag(c.tag)
				emit('Unknown', True)
				continue
			emit(v, bool(c.tag))
			continue
		values = values_all[idx : idx + len(run)]
		idx += len(run)
		# units: a tag plus the literals following it (leading literals attach to the first unit)
		units: list[list[tuple[Chip, str | None]]] = []
		cur: list[tuple[Chip, str | None]] = []
		for c, v in zip(run, values, strict=True):
			if c.tag and any(cc.tag for cc, _v in cur):
				units.append(cur)
				cur = []
			cur.append((c, v))
		if cur:
			units.append(cur)
		# chain groups: consecutive units stay chained while the previous unit has no trailing
		# literal — text between two optional tags breaks the chain (ADR 0141)
		groups: list[list[list[tuple[Chip, str | None]]]] = []
		for unit in units:
			if groups and not _unit_trailing_literal(groups[-1][-1]):
				groups[-1].append(unit)
			else:
				groups.append([unit])
		for group in groups:
			winner = next((u for u in group if any(c.tag and v for c, v in u)), None)
			if winner is None:
				if len(units) == 1 and not any(c.tag for c, _v in units[0]):
					for c, v in units[0]:
						emit(v, bool(c.tag))
				continue
			for c, v in winner:
				emit(v, bool(c.tag))
	return ''.join(out)


@dataclass(frozen=True)
class Target:
	"""Where a file belongs: the album folder (a tuple of components), the disc folder if any, the file name."""

	album_dir: tuple[str, ...]
	disc_dir: str
	filename: str
	extra: dict = field(default_factory=dict, compare=False)


def target(
	t: Template, tags: dict[str, str], suffix: str = '.flac', separator: str = DEFAULT_SEPARATOR
) -> Target:
	"""The folder levels, the disc folder and the file name of a file; raises MissingTag for a file
	name or disc folder tag, or ValueError for an empty file name. A folder level never fails: an
	empty one renders "Unknown" whole, an empty required tag in one contributes "Unknown" in place
	(ADR 0138). `suffix` is the file's own extension."""
	album_dir = tuple(
		render_level(level, tags, folder=True, separator=separator) or 'Unknown'
		for level in t.folders
	)
	disc_dir = (
		render_level(t.disc_folder, tags, separator=separator) if t.disc_folder is not None else ''
	)
	stem = render_level(t.filename, tags, separator=separator)
	if not stem or not all(album_dir):
		raise ValueError('a name is empty after cleaning')
	return Target(album_dir, disc_dir, f'{stem}{suffix}')


# --- the string naming template (branch experiment, ADR 0143) ---
# %tag% placeholders (short names below, case-insensitive) and {...} blocks that are dropped
# whole when any placeholder inside them resolves empty; '/' separates path segments.
STRING_TAG_ALIASES: dict[str, str] = {
	'albumartist': 'ALBUMARTIST',
	'artist': 'ARTIST',
	'albumartistsort': 'ALBUMARTISTSORT',
	'artistinitial': 'ARTISTINITIAL',
	'album': 'ALBUM',
	'version': 'VERSION',
	'albumversion': 'ALBUM_VERSION',
	'edition': 'ALBUM_EDITION',
	'albumedition': 'ALBUM_EDITION',
	'format': 'ALBUM_FORMAT',
	'albumformat': 'ALBUM_FORMAT',
	'catalog': 'CATALOGNUMBER',
	'catalognumber': 'CATALOGNUMBER',
	'year': 'DATE',
	'date': 'DATE',
	'originalyear': 'ORIGINALDATE',
	'originaldate': 'ORIGINALDATE',
	'disc': 'DISCNUMBER',
	'track': 'TRACKNUMBER',
	'title': 'TITLE',
	'discsubtitle': 'DISCSUBTITLE',
}
_PLACEHOLDER = re.compile(
	r'%([A-Za-z]+)'
)  # %tag with no closing %: the name ends at the first non-letter
FORBIDDEN_STRING_LITERAL = re.compile(r'[\\:*?"<>|\x00-\x1f]')


def validate_string_template(s: str) -> list[str]:
	"""Errors in a string naming template: unknown or malformed placeholders, unbalanced braces,
	path-forbidden literal characters. Empty means "use the chip template", so it is valid here."""
	if not s.strip():
		return []
	errors: list[str] = []
	for m in _PLACEHOLDER.finditer(s):
		if m.group(1).lower() not in STRING_TAG_ALIASES:
			errors.append(f'unknown tag %{m.group(1)}%')
	if '%' in _PLACEHOLDER.sub('', s):
		errors.append('a % does not form a complete %tag% placeholder')
	depth = 0
	for ch in s:
		if ch == '{':
			depth += 1
		elif ch == '}':
			depth -= 1
			if depth < 0:
				errors.append('a } has no matching {')
				break
	if depth > 0:
		errors.append('a { is never closed')
	literals = _PLACEHOLDER.sub('', s).replace('{', '').replace('}', '').replace('/', '')
	if FORBIDDEN_STRING_LITERAL.search(literals):
		errors.append('literal text must not contain \\ : * ? " < > |')
	return errors


def _string_value(key: str, tags: dict[str, str], separator: str) -> str:
	"""One placeholder's rendered value ('' when the tag is empty or unusable as a number)."""
	raw = _value(tags, key).strip()
	if not raw:
		return ''
	if key == 'TRACKNUMBER':
		n = _leading(raw)
		return str(int(n)).zfill(2) if n else ''
	if key == 'DISCNUMBER':
		n = _leading(raw)
		return str(int(n)) if n else ''
	if key in ('DATE', 'ORIGINALDATE'):
		return clean(raw[:4]).replace('_', separator)
	return clean(raw).replace('_', separator)


def render_string_template(s: str, tags: dict[str, str], separator: str = DEFAULT_SEPARATOR) -> str:
	"""Render a string naming template to a slash-joined path. Raises ValueError on a malformed
	placeholder (validate_string_template catches those at save time)."""

	def parse(text: str) -> tuple[str, bool]:
		"""(rendered, any_empty_tag): a {...} block whose inside had an empty tag renders ''."""
		out: list[str] = []
		empty = False
		i = 0
		while i < len(text):
			if text[i] == '{':
				depth, j = 1, i + 1
				while j < len(text) and depth:
					depth += (text[j] == '{') - (text[j] == '}')
					j += 1
				if depth:
					raise ValueError('a { is never closed in the naming template')
				rendered, inner_empty = parse(text[i + 1 : j - 1])
				out.append('' if inner_empty else rendered)
				i = j
			elif text[i] == '%':
				m = _PLACEHOLDER.match(text, i)
				if not m or m.group(1).lower() not in STRING_TAG_ALIASES:
					raise ValueError(f'unknown tag at {text[i:]!r} in the naming template')
				v = _string_value(STRING_TAG_ALIASES[m.group(1).lower()], tags, separator)
				if not v:
					empty = True
				out.append(v)
				i = m.end()
			else:
				out.append(text[i])
				i += 1
		return ''.join(out), empty

	return parse(s)[0]


def target_string(
	s: str, tags: dict[str, str], suffix: str = '.flac', separator: str = DEFAULT_SEPARATOR
) -> Target:
	"""A file's place under a string naming template: every rendered segment but the last is a
	folder, the last is the file name; empty segments are skipped. Raises ValueError when the
	rendered path is empty."""
	parts = [p.strip() for p in render_string_template(s, tags, separator).split('/')]
	parts = [p for p in parts if p]
	if not parts:
		raise ValueError('the naming template produced an empty path')
	return Target(tuple(parts[:-1]), '', f'{parts[-1]}{suffix}')
