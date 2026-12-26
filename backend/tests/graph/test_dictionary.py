"""닫힌 사전 파일과 이름 규칙 표의 앞뒤가 맞는지."""

import unicodedata
from collections import defaultdict

from chigis.graph.dictionary import TEMPLE_NAME_RULE, Entry, load_dictionary
from chigis.graph.names import TEMPLE_NAME_HANJA, category_of

DICTIONARY, DIGEST = load_dictionary()
BY_ID = {entry.id: entry for entry in DICTIONARY.entities}


def test_every_id_is_unique_and_starts_with_its_kind() -> None:
    assert len(BY_ID) == len(DICTIONARY.entities)
    assert all(entry.id.startswith(f"{entry.kind}:") for entry in DICTIONARY.entities)
    assert len(DIGEST) == 64


def test_a_form_shared_by_several_names_can_be_told_apart_by_country_or_year() -> None:
    owners: dict[str, list[Entry]] = defaultdict(list)
    for entry in DICTIONARY.entities:
        for form in entry.forms:
            owners[form.text].append(entry)
    shared = {text: entries for text, entries in owners.items() if len(entries) > 1}

    assert shared
    for text, entries in shared.items():
        assert all(category_of(e) == "king" and e.dynasty and e.reign_start for e in entries), text


def test_names_written_without_spaces_point_at_entries_that_exist() -> None:
    assert DICTIONARY.heritage_names
    for name, entities in DICTIONARY.heritage_names.items():
        assert entities, name
        assert set(entities) <= set(BY_ID), name


def test_every_temple_name_has_its_hanja() -> None:
    temple_names = {
        form.text
        for entry in DICTIONARY.entities
        for form in entry.forms
        if form.rule == TEMPLE_NAME_RULE
    }

    assert temple_names == set(TEMPLE_NAME_HANJA)
    for hanja in (h for values in TEMPLE_NAME_HANJA.values() for h in values):
        assert unicodedata.normalize("NFC", hanja) == hanja
