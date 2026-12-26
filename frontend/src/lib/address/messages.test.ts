import { describe, expect, it } from "vitest";
import { addressEn } from "./messages.en";
import { addressKo } from "./messages.ko";

type Node = string | ((...args: never[]) => string) | { [key: string]: Node };

/** 열쇠의 경로와 종류(글자, 인자 n개인 함수) */
function shape(node: Node, path = ""): string[] {
  if (typeof node === "string") return [`${path}: string`];
  if (typeof node === "function") return [`${path}: function(${node.length})`];
  return Object.entries(node).flatMap(([key, value]) => shape(value, path ? `${path}.${key}` : key));
}

/** 함수에는 알아보기 쉬운 값을 넣어 문장을 만든다. */
function sentences(node: Node): string[] {
  if (typeof node === "string") return [node];
  if (typeof node === "function") return [(node as (...args: unknown[]) => string)("가", 1, 2)];
  return Object.values(node).flatMap(sentences);
}

describe("주소 문구", () => {
  it("두 사전의 모양이 같다", () => {
    expect(shape(addressEn)).toEqual(shape(addressKo));
  });

  it("빈 문장이 없다", () => {
    for (const sentence of [...sentences(addressKo), ...sentences(addressEn)]) expect(sentence.trim()).not.toBe("");
  });

  it("어림한 자리를 정확한 위치라고 하지 않고 확률이라고 부르지 않는다", () => {
    for (const sentence of sentences(addressKo)) expect(sentence).not.toMatch(/정확한 위치|확률|정확도/);
    for (const sentence of sentences(addressEn)) expect(sentence).not.toMatch(/exact location|probabilit|accura/i);
  });

  it("영어의 수와 단위는 띄우고 한국어는 붙인다", () => {
    expect(addressKo.quality.estimate(150)).toBe("어림 150m");
    expect(addressEn.quality.estimate(150)).toBe("Estimate, 150 m");
    expect(addressKo.card.shops(100)).toContain("원(100m)");
    expect(addressEn.card.shops(100)).toContain("100 m circle");
  });

  it("지시서가 정한 문장과 같다", () => {
    expect(addressKo.picker.showing("361", "10")).toBe("모두 361건 가운데 10건입니다. 번호까지 적으면 좁혀집니다.");
    expect(addressKo.picker.near).toBe("그 번호는 자료에 없습니다. 가까운 번호를 보입니다.");
    expect(addressKo.picker.none).toBe(
      "찾지 못했습니다. ‘첨성로 140-25’, ‘황남동 118-4’처럼 적거나 건물 이름을 적어 주세요.",
    );
    expect(addressKo.card.entrance).toBe("건물 출입구의 좌표입니다.");
    expect(addressKo.card.shops(100)).toBe(
      "이 건물에 있는 가게의 좌표로 찍은 자리입니다. 실제 건물은 대개 원(100m) 안에 있습니다.",
    );
    expect(addressKo.card.estimateNote(300)).toBe(
      "실제 건물은 대개 원(300m) 안에 있습니다. 지도에서 건물을 찾아 누르면 그 격자를 봅니다.",
    );
    expect(addressKo.card.unknownPosition("가상동")).toBe("이 주소의 자리는 모릅니다. 가상동의 대략적인 범위를 보입니다.");
    expect(addressKo.card.withheld("가상동")).toBe(
      "위치를 공개하지 않는 건물입니다. 가상동의 대략적인 범위를 보입니다.",
    );
    expect(addressKo.card.cellSelected).toBe(
      "표시한 자리의 격자를 골랐습니다. 건물이 다른 격자에 있으면 지도에서 누르세요.",
    );
    expect(addressKo.zone.filled("첨성로 140-25")).toBe("‘첨성로 140-25’의 자리로 채웠습니다.");
    expect(addressKo.zone.estimated("첨성로 140-25", 300)).toBe(
      "‘첨성로 140-25’의 어림한 자리로 채웠습니다. 실제 건물은 대개 300m 안에 있으니 지도에서 확인해 주세요.",
    );
    expect(addressKo.zone.areaOnly("가상동")).toBe(
      "이 주소는 가상동의 범위만 압니다. 지도에서 자리를 확인해 좌표를 넣거나 구역을 직접 그려 주세요.",
    );
    expect(addressKo.zone.useName("첨성로 140-25")).toBe("구역 이름으로 ‘첨성로 140-25’ 쓰기");
    expect(addressEn.picker.showing("361", "10")).toBe(
      "Showing 10 of 361 addresses. Add a building number to narrow them down.",
    );
    expect(addressEn.picker.none).toBe(
      "Nothing found. Enter it in Korean: a road address such as ‘첨성로 140-25’, a lot number such as ‘황남동 118-4’, or a building name.",
    );
    expect(addressEn.zone.estimated("첨성로 140-25", 300)).toBe(
      "Filled in with an estimated position for ‘첨성로 140-25’. The building is usually within 300 m, so check it on the map.",
    );
  });
});
