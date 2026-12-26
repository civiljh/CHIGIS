"""자동 기준점을 그대로 `/georef/fit`에 보내면 문서의 도엽별 표와 같아야 한다(0.2m 안)."""

import pytest
from fastapi.testclient import TestClient

from chigis.georef.result import GeorefDocument

URL = "/api/v1/georef/fit"


def assert_fit_gives_the_table_of(client: TestClient, document: GeorefDocument) -> None:
    for sheet in document.sheets:
        used = [p for p in document.points if p.sheet == sheet.id and p.used]
        body = {
            "sheet": sheet.id,
            "transform": document.trial.transform,
            "points": [{"old": list(p.old), "target": list(p.target)} for p in used],
        }

        response = client.post(URL, json=body)

        assert response.status_code == 200, response.text
        fitted = response.json()
        assert [p["pixel"] for p in fitted["points"]] == [list(p.pixel) for p in used]
        for entry, transform in zip(fitted["transforms"], document.transforms, strict=True):
            expected = transform.sheets[sheet.id]
            if expected is None:
                assert entry["cv"] is None, (sheet.id, entry)
                continue
            assert entry["cv"] is not None, (sheet.id, entry)
            assert entry["cv"]["points"] == expected.points
            found = [entry["cv"][key] for key in ("median_m", "p90_m", "rmse_m")]
            wanted = [expected.median_m, expected.p90_m, expected.rmse_m]
            assert found == pytest.approx(wanted, abs=0.2), (sheet.id, entry["id"])
        for given, point in zip(fitted["points"], used, strict=True):
            if point.residual is None:
                assert given["residual"] is None
            else:
                assert given["residual"] == pytest.approx(list(point.residual), abs=0.2)
