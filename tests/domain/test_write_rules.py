"""The rules every write obeys, whatever the file format: one version step, one row moved, ids that resolve exactly once."""
import pytest

from panoptic_board.domain.board import write_rules as rules
from panoptic_board.domain.board.model import BoardError


def fingerprints(**sections):
    return rules.snapshot({name: [dict(id=i, v=v) for i, v in items.items()] for name, items in sections.items()}, title="t")


# ---- the version moves by exactly one
def test_the_next_version_is_one_more():
    assert rules.next_version(0) == 1 and rules.next_version(41) == 42


@pytest.mark.parametrize("before,after", [(3, 3), (3, 5), (3, 2), (3, 0)])
def test_a_version_that_does_not_move_by_exactly_one_is_refused(before, after):
    with pytest.raises(rules.VersionStep):
        rules.assert_version_step(before, after)


def test_a_version_that_moves_by_one_passes():
    rules.assert_version_step(3, 4)


# ---- one row changes, nothing else
def test_changing_only_the_target_passes():
    before = fingerprints(decisions={"A": 1, "B": 1})
    after = fingerprints(decisions={"A": 2, "B": 1})
    rules.assert_single_row_changed(before, after, "A")


def test_touching_another_row_is_refused_and_names_it():
    before = fingerprints(decisions={"A": 1, "B": 1})
    after = fingerprints(decisions={"A": 2, "B": 2})
    with pytest.raises(rules.StrayChange, match="also touched B"):
        rules.assert_single_row_changed(before, after, "A")


def test_removing_another_row_is_a_stray_change_too():
    before = fingerprints(decisions={"A": 1, "B": 1})
    after = fingerprints(decisions={"A": 2})
    with pytest.raises(rules.StrayChange, match="B"):
        rules.assert_single_row_changed(before, after, "A")


def test_adding_only_appends_the_new_row():
    before = fingerprints(decisions={"A": 1})
    after = fingerprints(decisions={"A": 1, "N": 1})
    rules.assert_single_row_changed(before, after, "N", added=True)


def test_adding_that_adds_nothing_is_refused():
    before = fingerprints(decisions={"A": 1})
    with pytest.raises(rules.StrayChange, match="to be added"):
        rules.assert_single_row_changed(before, fingerprints(decisions={"A": 1}), "N", added=True)


def test_adding_that_also_edits_an_old_row_is_refused():
    before = fingerprints(decisions={"A": 1})
    after = fingerprints(decisions={"A": 2, "N": 1})
    with pytest.raises(rules.StrayChange, match="A"):
        rules.assert_single_row_changed(before, after, "N", added=True)


def test_the_title_is_part_of_the_fingerprint():
    before = rules.snapshot({"decisions": []}, title="one")
    after = rules.snapshot({"decisions": []}, title="two")
    with pytest.raises(rules.StrayChange, match="title"):
        rules.assert_single_row_changed(before, after, "A")


def test_every_rule_error_is_a_board_error():
    assert issubclass(rules.WriteRuleError, BoardError)
    assert all(issubclass(e, rules.WriteRuleError) for e in (rules.VersionStep, rules.StrayChange, rules.UnknownRow, rules.AmbiguousRow, rules.DuplicateId))


# ---- an id is resolved exactly once
def test_an_id_found_once_resolves_to_its_section():
    assert rules.resolve_row([("decisions", "A"), ("actions", "B")], "B") == ("actions", "B")


def test_an_unknown_id_writes_nothing():
    with pytest.raises(rules.UnknownRow, match="Z"):
        rules.resolve_row([("decisions", "A")], "Z")


def test_an_ambiguous_id_writes_nothing():
    with pytest.raises(rules.AmbiguousRow, match="2"):
        rules.resolve_row([("decisions", "A"), ("actions", "A")], "A")


# ---- ids are unique
def test_ids_must_be_unique():
    rules.assert_unique_ids(["A", "B"])
    with pytest.raises(rules.DuplicateId, match="A"):
        rules.assert_unique_ids(["A", "B", "A"])


# ---- the same strictness as the CLI's own verification (order, position, section)
def _fp(**sections):
    """sections: name -> list of (id, value) in order."""
    return rules.snapshot({n: [dict(id=i, v=v) for i, v in items] for n, items in sections.items()}, title="t")


STRICT_REFUSED = [
    pytest.param(dict(A=[("A", 1), ("B", 1)]), dict(A=[("B", 1)]), "A", None, False, id="deleting-the-target-row"),
    pytest.param(dict(D=[("A", 1), ("B", 1)]), dict(D=[("B", 1), ("A", 2)]), "A", None, False, id="reordering-the-rows"),
    pytest.param(dict(D=[("A", 1), ("B", 1)]), dict(D=[("N", 1), ("A", 1), ("B", 1)]), "N", None, True, id="adding-not-at-the-end"),
    pytest.param(dict(D=[("A", 1)], E=[("A", 1)]), dict(D=[("A", 1)], E=[("A", 2)]), "A", "D", False, id="the-same-id-in-another-section"),
    pytest.param(dict(D=[("A", 1)], E=[("B", 1)]), dict(D=[("A", 1)], E=[("B", 2)]), "B", "D", False, id="the-row-in-the-wrong-section"),
]


@pytest.mark.parametrize("before,after,target,section,added", STRICT_REFUSED)
def test_the_write_rules_refuse_what_the_cli_verification_refuses(before, after, target, section, added):
    with pytest.raises(rules.StrayChange):
        rules.assert_single_row_changed(_fp(**before), _fp(**after), target, added=added, section=section)


def test_adding_at_the_end_of_its_own_section_passes_even_with_other_sections_after_it():
    rules.assert_single_row_changed(_fp(D=[("A", 1)], E=[("B", 1)]), _fp(D=[("A", 1), ("N", 1)], E=[("B", 1)]), "N", added=True, section="D")


def test_changing_the_target_in_place_passes_with_its_section():
    rules.assert_single_row_changed(_fp(D=[("A", 1), ("B", 1)]), _fp(D=[("A", 2), ("B", 1)]), "A", section="D")


@pytest.mark.parametrize("before,after,target,section,added", STRICT_REFUSED[:3])
def test_the_id_only_form_is_as_strict_about_order_and_deletion(before, after, target, section, added):
    with pytest.raises(rules.StrayChange):
        rules.assert_single_row_changed(_fp(**before), _fp(**after), target, added=added)
