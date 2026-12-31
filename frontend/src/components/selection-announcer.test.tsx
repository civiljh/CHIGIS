import { render } from "@testing-library/react";
import { beforeEach, describe, expect, it } from "vitest";
import { SelectionAnnouncer } from "@/components/selection-announcer";
import type { CellDetail } from "@/lib/api";
import { setLanguage } from "@/lib/i18n/language";
import { initialMapState, useMapStore } from "@/lib/store";
import { makeCell } from "@/test-utils/api-fixtures";

const POINT = { lon: 129.3, lat: 35.9 };
const FAR = [{ code: "far_from_known_sites", message: "알려진 유산에서 먼 곳입니다." }];

beforeEach(() => {
  useMapStore.setState(initialMapState);
});

function announce(cell: CellDetail): string {
  useMapStore.setState({ selection: { status: "ready", target: POINT, cell } });
  return render(<SelectionAnnouncer />).container.textContent ?? "";
}

describe("선택한 격자를 읽어 주기", () => {
  it("알려진 유산에서 먼 격자는 종합 위험도 바로 뒤에 '근거 부족'을 읽는다", () => {
    const cell = makeCell({ warnings: FAR, heritage: { overlaps: [], nearest: null } });

    expect(announce(cell)).toBe(
      "선택한 격자: 종합 위험도 87.2 높음, 근거 부족, 데이터 신뢰도 66.4 높음, 예측 불확실성 12.3 보통",
    );
  });

  it("겹치는 구역이 있으면 그것을 먼저 읽고, '근거 부족'은 여전히 위험도 뒤다", () => {
    expect(announce(makeCell({ warnings: FAR }))).toContain(
      "선택한 격자: 지정·보호구역과 겹칩니다, 종합 위험도 87.2 높음, 근거 부족, 데이터 신뢰도 66.4 높음",
    );
  });

  it("경고가 없으면 읽지 않는다", () => {
    expect(announce(makeCell())).not.toContain("근거 부족");
  });

  it("영어에서는 'Limited evidence'를 읽는다", () => {
    setLanguage("en");

    expect(announce(makeCell({ warnings: FAR, heritage: { overlaps: [], nearest: null } }))).toMatch(
      /^Selected cell: Overall risk 87\.2 [^,]+, Limited evidence, Data confidence /,
    );
  });
});
