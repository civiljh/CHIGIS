import time

import pytest

from chigis.ingest.errors import InvalidDownloadError
from chigis.ingest.xml import child_text, parse_xml
from tests.data_support import ENTITY_XML

BILLION_LAUGHS = (
    '<?xml version="1.0"?><!DOCTYPE lolz [<!ENTITY a "시험용">'
    '<!ENTITY b "&a;&a;&a;&a;&a;&a;&a;&a;&a;&a;"><!ENTITY c "&b;&b;&b;&b;&b;&b;&b;&b;&b;&b;">'
    "]><lolz>&c;&c;&c;&c;&c;</lolz>"
).encode()


def test_parse_reads_cdata_and_strips_whitespace() -> None:
    root = parse_xml(
        "<result><a>\n  <![CDATA[ 시험용 값 ]]>\n </a><b><![CDATA[]]></b><c/></result>".encode(),
        label="시험",
    )

    assert child_text(root, "a") == "시험용 값"
    assert child_text(root, "b") is None
    assert child_text(root, "c") is None
    assert child_text(root, "missing") is None


@pytest.mark.parametrize("payload", [ENTITY_XML, BILLION_LAUGHS])
def test_entity_declarations_are_rejected_before_expansion(payload: bytes) -> None:
    started = time.monotonic()
    with pytest.raises(InvalidDownloadError) as caught:
        parse_xml(payload, label="시험 응답")

    assert time.monotonic() - started < 1.0
    assert "시험 응답" in str(caught.value)
    assert "시험용 엔티티" not in str(caught.value)


def test_doctype_without_entities_is_rejected_too() -> None:
    with pytest.raises(InvalidDownloadError):
        parse_xml(b'<?xml version="1.0"?><!DOCTYPE result><result/>', label="시험")


def test_utf16_encoded_doctype_is_rejected() -> None:
    payload = '<?xml version="1.0" encoding="utf-16"?><!DOCTYPE r [<!ENTITY e "x">]><r>&e;</r>'

    with pytest.raises(InvalidDownloadError):
        parse_xml(payload.encode("utf-16"), label="시험")


@pytest.mark.parametrize("payload", [b"<html><body>", b"", b"not xml at all", b"<a></b>"])
def test_malformed_input_is_rejected_without_echoing_it(payload: bytes) -> None:
    with pytest.raises(InvalidDownloadError) as caught:
        parse_xml(payload, label="시험")

    assert "not xml at all" not in str(caught.value)
