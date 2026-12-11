"""The library layout: the default template equals bliss.py, and the planner's rules (ADR 0037, 0010)."""

import json
from pathlib import Path, PurePosixPath

import pytest

from library import planner, template
from library.planner import Item
from library.template import Chip, Template

GOLDEN = json.loads((Path(__file__).parent / 'data' / 'bliss_golden.json').read_text())


def items(album: dict, prefix: str = '') -> list[Item]:
	return [
		Item(PurePosixPath(f'{prefix}in/{album["name"]}_{i}.flac'), f['tags'])
		for i, f in enumerate(album['files'])
	]


@pytest.mark.parametrize('album', GOLDEN, ids=[a['name'] for a in GOLDEN])
def test_the_default_template_gives_what_bliss_gives(album: dict) -> None:
	"""bliss_golden.json was produced by running the discogs bliss.py (get_target_path_and_filename and
	multi_disc_albums) on these tags once; Tagwright must name files exactly the same."""
	plan = planner.plan(items(album), template.default())
	assert not plan.unplaced
	assert not plan.skipped
	assert sorted(str(m.dst) for m in plan.moves) == sorted(f['expected'] for f in album['files'])


def tags(**kw: str) -> dict[str, str]:
	return {
		'ALBUMARTIST': 'A',
		'ALBUM': 'Al',
		'TITLE': 'T',
		'TRACKNUMBER': '1',
		'DISCNUMBER': '1',
		**kw,
	}


def run(
	files: dict[str, dict[str, str]],
	t: Template | None = None,
	discs: set[tuple[str, ...]] | None = None,
	separator: str = '_',
	template_string: str = '',
) -> planner.Plan:
	return planner.plan(
		[Item(PurePosixPath(p), x) for p, x in files.items()],
		t or template.default(),
		lambda d: d in (discs or set()),
		separator=separator,
		template_string=template_string,
	)


class TestRules:
	def test_a_file_in_place_is_not_moved(self) -> None:
		p = run({'A/Al/01_01_T.flac': tags()})
		assert (p.moves, p.in_place) == ([], 1)

	def test_an_empty_folder_tag_becomes_unknown_but_filename_tags_still_block(self) -> None:
		p = run(
			{
				'x.flac': tags(TITLE=''),
				'y.flac': {**tags(), 'DISCNUMBER': ''},
				'z.flac': tags(ALBUMARTIST='', ARTIST='Fallback Artist'),
			}
		)
		# ADR 0138: a folder level is never empty — Unknown in place, no silent ARTIST fallback
		assert [str(m.dst) for m in p.moves] == ['Unknown/Al/01_01_T.flac']
		assert {str(u.path): u.reason for u in p.unplaced} == {
			'x.flac': 'TITLE is empty',
			'y.flac': 'DISCNUMBER is empty',
		}

	def test_a_punctuation_only_name_is_kept_not_emptied(self) -> None:
		# an artist named "!!!" (owner, 2026-12-10): slugify would empty it; clean() keeps it,
		# while truly forbidden punctuation ("???") still sanitizes away to Unknown
		p = run({'x.flac': tags(ALBUM='???')})
		assert [str(m.dst) for m in p.moves] == ['A/Unknown/01_01_T.flac']
		p2 = run({'x.flac': tags(ALBUMARTIST='!!!')})
		assert str(p2.moves[0].dst) == '!!!/Al/01_01_T.flac'

	def test_a_later_single_disc_file_joins_an_existing_multi_disc_album(self) -> None:
		p = run({'x.flac': tags()}, discs={('A', 'Al')})
		assert str(p.moves[0].dst) == 'A/Al/Disc 1/01_01_T.flac'

	def test_one_file_of_disc_two_makes_the_whole_album_multi_disc(self) -> None:
		p = run({'a.flac': tags(), 'b.flac': tags(DISCNUMBER='2', TITLE='U')})
		assert sorted(str(m.dst) for m in p.moves) == [
			'A/Al/Disc 1/01_01_T.flac',
			'A/Al/Disc 2/02_01_U.flac',
		]

	def test_albums_are_judged_each_by_themselves(self) -> None:
		p = run({'a.flac': tags(ALBUM='One'), 'b.flac': tags(ALBUM='Two', DISCNUMBER='2')})
		assert sorted(str(m.dst) for m in p.moves) == [
			'A/One/01_01_T.flac',
			'A/Two/Disc 2/02_01_T.flac',
		]

	def test_case_only_differences_are_renames_not_new_folders(self) -> None:
		p = run({'a_burgh/Al/01_01_T.flac': tags(ALBUMARTIST='A_Burgh')})
		assert [(str(m.src), str(m.dst), m.case_only) for m in p.moves] == [
			('a_burgh/Al/01_01_T.flac', 'A_Burgh/Al/01_01_T.flac', True)
		]

	def test_the_first_spelling_of_a_folder_wins(self) -> None:
		p = run(
			{
				'a.flac': tags(ALBUMARTIST='Chris De Burgh', TITLE='A'),
				'b.flac': tags(ALBUMARTIST='Chris de Burgh', TITLE='B'),
			}
		)
		assert [str(m.dst) for m in p.moves] == ['Chris_De_Burgh/Al/01_01_A.flac']
		assert 'differently' in p.skipped[0].reason
		assert str(p.skipped[0].path) == 'b.flac'

	def test_two_files_with_the_same_name_do_not_both_move(self) -> None:
		p = run({'a.flac': tags(), 'b.flac': tags()})
		assert len(p.moves) == 1
		assert 'wanted by' in p.skipped[0].reason

	def test_unicode_forms_of_the_same_name_are_the_same_place(self) -> None:
		nfd = 'Café'  # e + combining acute
		p = run({f'{nfd}/Al/01_01_T.flac': tags(ALBUMARTIST='Café')})
		assert p.in_place + len(p.moves) == 1

	def test_the_plan_is_deterministic(self) -> None:
		files = {f'{c}.flac': tags(TITLE=c) for c in 'dcba'}
		assert [str(m.src) for m in run(files).moves] == ['a.flac', 'b.flac', 'c.flac', 'd.flac']

	def test_disc_dirs_are_found_from_paths(self) -> None:
		paths = [
			PurePosixPath('A/Al/Disc 1/x.flac'),
			PurePosixPath('A/Al/CD2/y.flac'),
			PurePosixPath('B/Bl/z.flac'),
		]
		assert planner.album_dirs_with_discs(paths) == {('A', 'Al')}


class TestMultiDisc:
	@pytest.mark.parametrize(
		('extra', 'multi'),
		[
			({}, False),
			({'DISCNUMBER': '2'}, True),
			({'DISCNUMBER': '1/2'}, True),
			({'DISCNUMBER': '1/1'}, False),
			({'DISCTOTAL': '3'}, True),
			({'TOTALDISCS': '2'}, True),
			({'DISCTOTAL': '1'}, False),
			({'DISCNUMBER': 'x'}, False),
		],
	)
	def test_detection(self, extra: dict[str, str], multi: bool) -> None:
		assert planner.is_multi_disc(tags(**extra)) is multi


class TestCustomTemplate:
	def custom(self) -> Template:
		return Template(
			folders=(
				(Chip('ALBUMARTIST'),),
				(Chip('DATE', fmt='year'), Chip(text=' - '), Chip('ALBUM')),
			),
			filename=(Chip('TRACKNUMBER', fmt='num', pad=3), Chip(text=' '), Chip('TITLE')),
		)

	def test_chips_literals_and_formats(self) -> None:
		p = run({'x.flac': tags(DATE='2020-05-06')}, self.custom())
		assert str(p.moves[0].dst) == 'A/2020 - Al/001 T.flac'

	def test_no_disc_folder_means_never_a_subfolder(self) -> None:
		p = run({'x.flac': tags(DATE='2020', DISCNUMBER='2')}, self.custom())
		assert str(p.moves[0].dst) == 'A/2020 - Al/001 T.flac'

	def test_a_fallback_chip_is_used_only_when_asked_for(self) -> None:
		t = Template(
			folders=((Chip('ALBUMARTIST', fallback='ARTIST'),), (Chip('ALBUM'),)),
			filename=(Chip('TITLE'),),
		)
		p = run({'x.flac': {**tags(ALBUMARTIST=''), 'ARTIST': 'Solo'}}, t)
		assert str(p.moves[0].dst) == 'Solo/Al/T.flac'

	def test_an_optional_tag_prints_only_with_a_value(self) -> None:
		t = Template(
			folders=((Chip('ALBUMARTIST'),),),
			filename=(
				Chip('DISCNUMBER', fmt='num', pad=2, optional=True),
				Chip(text='_', optional=True),
				Chip('TITLE'),
			),
		)
		assert str(run({'x.flac': tags(DISCNUMBER='')}, t).moves[0].dst) == 'A/T.flac'
		assert str(run({'x.flac': tags(DISCNUMBER='3')}, t).moves[0].dst) == 'A/03_T.flac'

	def test_an_optional_group_drops_its_literal_text(self) -> None:
		t = Template(
			folders=(
				(Chip('ALBUMARTIST'),),
				(
					Chip('DATE', fmt='year', optional=True),
					Chip(text=' - ', optional=True),
					Chip('ALBUM'),
				),
			),
			filename=(Chip('TITLE'),),
		)
		assert str(run({'x.flac': tags(DATE='')}, t).moves[0].dst) == 'A/Al/T.flac'
		assert str(run({'x.flac': tags(DATE='2020-05-06')}, t).moves[0].dst) == 'A/2020 - Al/T.flac'

	def test_an_all_optional_folder_level_is_valid_and_unknown_when_empty(self) -> None:
		t = Template(
			folders=(
				(Chip('ALBUMARTIST'),),
				(Chip('DATE', fmt='year', optional=True),),
				(Chip('ALBUM'),),
			),
			filename=(Chip('TITLE'),),
		)
		assert template.validate(t)[0] == []  # ADR 0138 supersedes ADR 0135's refusal
		assert str(run({'x.flac': tags(DATE='')}, t).moves[0].dst) == 'A/Unknown/Al/T.flac'
		assert str(run({'x.flac': tags(DATE='2020')}, t).moves[0].dst) == 'A/2020/Al/T.flac'

	def test_side_by_side_optional_tags_are_a_fallback_chain_never_both(self) -> None:
		t = Template(
			folders=(
				(Chip('ALBUMARTIST', optional=True), Chip('ARTIST', optional=True)),
				(Chip('ALBUM'),),
			),
			filename=(Chip('TITLE'),),
		)
		both = run({'x.flac': tags(ARTIST='X')}, t)
		assert str(both.moves[0].dst) == 'A/Al/T.flac'  # album artist wins, never both
		fallback = run({'x.flac': {**tags(ALBUMARTIST=''), 'ARTIST': 'Solo'}}, t)
		assert str(fallback.moves[0].dst) == 'Solo/Al/T.flac'
		neither = run({'x.flac': tags(ALBUMARTIST='', ARTIST='')}, t)
		assert str(neither.moves[0].dst) == 'Unknown/Al/T.flac'

	def test_original_year_falls_back_to_year(self) -> None:
		t = Template(
			folders=(
				(Chip('ALBUMARTIST'),),
				(
					Chip('ORIGINALDATE', fmt='year', optional=True),
					Chip('DATE', fmt='year', optional=True),
				),
				(Chip('ALBUM'),),
			),
			filename=(Chip('TITLE'),),
		)
		both = run({'x.flac': tags(ORIGINALDATE='1999-05-01', DATE='2020')}, t)
		assert str(both.moves[0].dst) == 'A/1999/Al/T.flac'
		fallback = run({'x.flac': tags(ORIGINALDATE='', DATE='2020')}, t)
		assert str(fallback.moves[0].dst) == 'A/2020/Al/T.flac'
		neither = run({'x.flac': tags(ORIGINALDATE='', DATE='')}, t)
		assert str(neither.moves[0].dst) == 'A/Unknown/Al/T.flac'

	def test_an_optional_tag_with_a_fallback_uses_it(self) -> None:
		t = Template(
			folders=((Chip('ALBUMARTIST', fallback='ARTIST', optional=True),), (Chip('ALBUM'),)),
			filename=(Chip('TITLE'),),
		)
		p = run({'x.flac': {**tags(ALBUMARTIST=''), 'ARTIST': 'Solo'}}, t)
		assert str(p.moves[0].dst) == 'Solo/Al/T.flac'

	def test_an_optional_int_chip_without_a_number_is_dropped_not_unplaced(self) -> None:
		t = Template(
			folders=((Chip('ALBUMARTIST'),),),
			filename=(Chip('DISCNUMBER', fmt='int', optional=True), Chip(text='-'), Chip('TITLE')),
		)
		assert (
			str(run({'x.flac': tags(DISCNUMBER='x')}, t).moves[0].dst) == 'A/T.flac'
		)  # ADR 0141: the "-" travels with Disc

	def test_the_artist_initial_ignores_a_leading_the(self) -> None:
		t = Template(
			folders=((Chip('ARTISTINITIAL'),), (Chip('ALBUMARTIST'),), (Chip('ALBUM'),)),
			filename=(Chip('TITLE'),),
		)
		p = run({'x.flac': tags(ALBUMARTIST='The Beatles')}, t)
		assert str(p.moves[0].dst) == 'B/The_Beatles/Al/T.flac'

	def test_an_empty_required_tag_before_a_resolving_optional_is_skipped(self) -> None:
		# ADR 0140: solid Album artist + optional Artist — album artist empty, artist known
		t = Template(
			folders=(
				(Chip('ALBUMARTIST'), Chip('ARTIST', optional=True)),
				(Chip('ALBUM'),),
			),
			filename=(Chip('TITLE'),),
		)
		skipped = run({'x.flac': {**tags(ALBUMARTIST=''), 'ARTIST': 'Solo'}}, t)
		assert str(skipped.moves[0].dst) == 'Solo/Al/T.flac'  # no Unknown_ prefix
		both = run({'x.flac': tags(ARTIST='X')}, t)
		assert str(both.moves[0].dst) == 'A_X/Al/T.flac'  # both present: separator joins them
		neither = run({'x.flac': tags(ALBUMARTIST='', ARTIST='')}, t)
		assert str(neither.moves[0].dst) == 'Unknown/Al/T.flac'

	def test_an_empty_required_filename_tag_before_an_optional_is_skipped_too(self) -> None:
		t = Template(
			folders=((Chip('ALBUMARTIST'),),),
			filename=(
				Chip('TRACKNUMBER', fmt='num', pad=2),
				Chip('DISCNUMBER', fmt='num', pad=2, optional=True),
				Chip('TITLE'),
			),
		)
		files = {'x.flac': tags(TRACKNUMBER='', DISCNUMBER='2')}
		assert str(run(files, t).moves[0].dst) == 'A/02_T.flac'

	def test_text_after_an_optional_belongs_to_it_and_breaks_the_chain(self) -> None:
		# ADR 0141: the "_" after Disc drops with Disc; Disc and Track, separated by text,
		# are independent optionals (no fallback chain between them)
		t = Template(
			folders=((Chip('ALBUMARTIST'),),),
			filename=(
				Chip('DISCNUMBER', fmt='num', pad=2, optional=True),
				Chip(text='_'),
				Chip('TRACKNUMBER', fmt='num', pad=2, optional=True),
				Chip(text='_'),
				Chip('TITLE'),
			),
		)
		both = run({'x.flac': tags(DISCNUMBER='1', TRACKNUMBER='2')}, t)
		assert str(both.moves[0].dst) == 'A/01_02_T.flac'
		no_disc = run({'x.flac': tags(DISCNUMBER='', TRACKNUMBER='2')}, t)
		assert str(no_disc.moves[0].dst) == 'A/02_T.flac'
		no_track = run({'x.flac': tags(DISCNUMBER='1', TRACKNUMBER='')}, t)
		assert str(no_track.moves[0].dst) == 'A/01_T.flac'
		neither = run({'x.flac': tags(DISCNUMBER='', TRACKNUMBER='')}, t)
		assert str(neither.moves[0].dst) == 'A/T.flac'

	def test_adjacent_optionals_without_text_still_chain(self) -> None:
		t = Template(
			folders=((Chip('ALBUMARTIST'),),),
			filename=(
				Chip('DISCNUMBER', fmt='num', pad=2, optional=True),
				Chip('TRACKNUMBER', fmt='num', pad=2, optional=True),
				Chip('TITLE'),
			),
		)
		files = {'x.flac': tags(DISCNUMBER='1', TRACKNUMBER='2')}
		assert str(run(files, t).moves[0].dst) == 'A/01_T.flac'  # disc wins, track chained away

	def test_adjacent_folder_values_are_joined_with_the_separator(self) -> None:
		t = Template(
			folders=(
				(Chip('ALBUMARTIST'),),
				(Chip('DATE', fmt='year'), Chip('ALBUM')),
			),
			filename=(Chip('TITLE'),),
		)
		files = {'x.flac': tags(DATE='2020-05-06')}
		assert str(run(files, t).moves[0].dst) == 'A/2020_Al/T.flac'
		assert str(run(files, t, separator=' ').moves[0].dst) == 'A/2020 Al/T.flac'

	def test_the_separator_replaces_spaces_inside_a_value(self) -> None:
		t = Template(folders=((Chip('ALBUMARTIST'),),), filename=(Chip('TITLE'),))
		files = {'x.flac': tags(ALBUMARTIST='The Beatles', TITLE='A Day In Life')}
		assert str(run(files, t).moves[0].dst) == 'The_Beatles/A_Day_In_Life.flac'
		assert str(run(files, t, separator='-').moves[0].dst) == 'The-Beatles/A-Day-In-Life.flac'
		assert str(run(files, t, separator=' ').moves[0].dst) == 'The Beatles/A Day In Life.flac'

	def test_an_optional_round_trips_through_json(self) -> None:
		t = Template(
			folders=((Chip('ALBUM', optional=True),),),
			filename=(Chip('TITLE', optional=True), Chip(text=' (live)', optional=True)),
			disc_folder=(
				Chip(text='Disc ', optional=True),
				Chip('DISCNUMBER', fmt='int', optional=True),
			),
		)
		assert Template.from_dict(json.loads(json.dumps(t.to_dict()))) == t

	def test_int_format_needs_a_number(self) -> None:
		t = Template(
			folders=((Chip('ALBUMARTIST'),),),
			filename=(Chip('DISCNUMBER', fmt='int'), Chip(text='-'), Chip('TITLE')),
		)
		assert str(run({'x.flac': tags(DISCNUMBER='02/3')}, t).moves[0].dst) == 'A/2-T.flac'
		assert run({'x.flac': tags(DISCNUMBER='x')}, t).unplaced

	def test_num_format_keeps_the_part_before_the_slash(self) -> None:
		t = Template(
			folders=((Chip('ALBUMARTIST'),),), filename=(Chip('TRACKNUMBER', fmt='num', pad=2),)
		)
		assert str(run({'x.flac': tags(TRACKNUMBER='3/12')}, t).moves[0].dst) == 'A/03.flac'


class TestStringTemplate:
	"""The string naming template trial (ADR 0143): %placeholders%, dropped {...} blocks."""

	S = '%albumartist/%album{/%disc}/{%track - }%title'

	def test_blocks_drop_whole_when_a_tag_inside_is_empty(self) -> None:
		both = run({'x.flac': tags(DISCNUMBER='2', TRACKNUMBER='3')}, template_string=self.S)
		assert str(both.moves[0].dst) == 'A/Al/2/03 - T.flac'
		no_disc = run({'x.flac': tags(DISCNUMBER='', TRACKNUMBER='3')}, template_string=self.S)
		assert str(no_disc.moves[0].dst) == 'A/Al/03 - T.flac'
		no_track = run({'x.flac': tags(DISCNUMBER='2', TRACKNUMBER='')}, template_string=self.S)
		assert str(no_track.moves[0].dst) == 'A/Al/2/T.flac'

	def test_a_block_with_any_empty_tag_drops_even_when_another_resolves(self) -> None:
		s = '%albumartist/{%originalyear-%year/}%album/%title'
		p = run({'x.flac': tags(ORIGINALDATE='', DATE='2020')}, template_string=s)
		assert str(p.moves[0].dst) == 'A/Al/T.flac'

	def test_separator_applies_inside_values(self) -> None:
		s = '%albumartist/%title'
		files = {'x.flac': tags(ALBUMARTIST='The Band', TITLE='A Day')}
		assert str(run(files, template_string=s).moves[0].dst) == 'The_Band/A_Day.flac'
		assert (
			str(run(files, template_string=s, separator='-').moves[0].dst) == 'The-Band/A-Day.flac'
		)

	def test_an_empty_render_is_unplaced(self) -> None:
		p = run({'x.flac': tags(TITLE='')}, template_string='{%title%}')
		assert p.moves == []
		assert p.unplaced

	def test_validation(self) -> None:
		assert template.validate_string_template('%bogus')
		assert template.validate_string_template('{%title')
		assert template.validate_string_template('100%')
		assert template.validate_string_template('%title') == []
		assert template.validate_string_template('%albumartist/%album') == []
		assert template.validate_string_template('') == []


class TestValidate:
	def test_the_default_is_valid_without_warnings(self) -> None:
		assert template.validate(template.default()) == ([], [])

	def test_round_trip_through_json(self) -> None:
		t = template.default()
		assert Template.from_dict(json.loads(json.dumps(t.to_dict()))) == t

	@pytest.mark.parametrize(
		'bad',
		[
			Template(folders=(), filename=(Chip('TITLE'),)),
			Template(folders=((),), filename=(Chip('TITLE'),)),
			Template(folders=((Chip('NOPE'),),), filename=(Chip('TITLE'),)),
			Template(folders=((Chip(text='only text'),),), filename=(Chip('TITLE'),)),
			Template(folders=((Chip('ALBUM'),),), filename=(Chip(text='a/b'), Chip('TITLE'))),
			Template(folders=((Chip('ALBUM'),),), filename=(Chip('TITLE', fmt='weird'),)),
			Template(folders=((Chip('ALBUM', fallback='NOPE'),),), filename=(Chip('TITLE'),)),
			Template(folders=((Chip('ALBUM'),),) * 5, filename=(Chip('TITLE'),)),
			Template(
				folders=((Chip('ALBUM'),),), filename=(Chip('TRACKNUMBER', fmt='num', pad=9),)
			),
		],
	)
	def test_errors(self, bad: Template) -> None:
		assert template.validate(bad)[0]

	def test_a_tag_twice_in_one_box_is_an_error_but_reuse_across_boxes_is_fine(self) -> None:
		duplicated = Template(
			folders=((Chip('ALBUMARTIST'), Chip('ALBUMARTIST')),),
			filename=(Chip('TITLE'),),
		)
		assert any('twice in this row' in e for e in template.validate(duplicated)[0])
		reused = Template(
			folders=((Chip('ALBUMARTIST'),), (Chip('ALBUM'),)),
			disc_folder=(Chip(text='Disc '), Chip('DISCNUMBER', fmt='int')),
			filename=(Chip('DISCNUMBER', fmt='num', pad=2), Chip(text='_'), Chip('TITLE')),
		)
		assert template.validate(reused)[0] == []

	def test_warnings_for_names_that_can_collide(self) -> None:
		t = Template(folders=((Chip('ALBUM'),),), filename=(Chip('TITLE'),))
		warnings = template.validate(t)[1]
		assert any('same name' in w for w in warnings)
		assert any('multi-disc' in w for w in warnings)
