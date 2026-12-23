"""받은 XML을 안전하게 읽는다. DTD와 엔티티 선언은 거부한다."""

# DOCTYPE(엔티티 선언 포함)을 만나면 바로 중단하는 파서만 쓰므로 표준 라이브러리로 충분하다.
import xml.etree.ElementTree as ET

from chigis.ingest.errors import InvalidDownloadError


class _DoctypeRejected(Exception):  # noqa: N818 - 내부 신호용
    pass


class _NoDoctypeBuilder(ET.TreeBuilder):
    def doctype(self, name: str, pubid: str, system: str) -> None:
        raise _DoctypeRejected


def parse_xml(data: bytes, *, label: str) -> ET.Element:
    """`label`은 오류 문구에 쓰는 이름(예: 상세 응답)이다. 입력 내용은 오류에 담지 않는다."""
    parser = ET.XMLParser(target=_NoDoctypeBuilder())  # noqa: S314 - DOCTYPE을 만나면 중단한다
    try:
        parser.feed(data)
        root = parser.close()
    except _DoctypeRejected:
        raise InvalidDownloadError(f"{label}에 DTD 또는 엔티티 선언이 있어 거부했습니다.") from None
    except ET.ParseError as exc:
        raise InvalidDownloadError(f"{label}이(가) 올바른 XML이 아닙니다({exc.msg}).") from exc
    if not isinstance(root, ET.Element):
        raise InvalidDownloadError(f"{label}에서 XML 내용을 읽지 못했습니다.")
    return root


def child_text(element: ET.Element, tag: str) -> str | None:
    """자식 요소의 글자를 앞뒤 공백 없이 돌려준다. 없거나 비어 있으면 None."""
    found = element.find(tag)
    if found is None or found.text is None:
        return None
    text = found.text.strip()
    return text or None
