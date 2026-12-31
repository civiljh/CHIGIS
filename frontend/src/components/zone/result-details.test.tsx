import "@/test-utils/trailing-slash";
import { act, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it } from "vitest";
import { ResultDetails } from "@/components/zone/result-details";
import type { FeatureStatus } from "@/lib/api/features";
import type { ZoneAnalysis } from "@/lib/api";
import { resetFeatures } from "@/lib/features/use-feature";
import { makeMeta, makeZoneAnalysis } from "@/test-utils/api-fixtures";
import { jsonResponse, stubFetch } from "@/test-utils/fetch";

beforeEach(resetFeatures);

const serveFeatures = (graph: FeatureStatus) =>
  stubFetch({
    "/api/v1/features": () => jsonResponse({ georef: "missing", graph, oldmap: "missing", embedding: "missing" }),
  });

const renderDetails = (analysis: ZoneAnalysis = makeZoneAnalysis()) =>
  render(<ResultDetails analysis={analysis} meta={makeMeta()} onOpenCell={() => undefined} />);

const links = () => screen.queryAllByRole("link", { name: /관계 찾아보기$/ });
/** 링크가 든 목록 줄의 첫 문단(유산 이름) */
const rowName = (link: HTMLElement) => link.closest("li")!.querySelector("p")!.textContent;

describe("구역 결과: 근거 부족 표시", () => {
  const far = [{ code: "far_from_known_sites", message: "가장 가까운 지정·보호구역이 3km보다 멉니다." }];
  const riskSection = () => screen.getByRole("heading", { level: 3, name: "위험도" }).closest("section")!;

  it("알려진 유산에서 먼 구역은 위험도 묶음의 막대 위에 '근거 부족'을 보인다", () => {
    serveFeatures("missing");
    renderDetails(makeZoneAnalysis({ warnings: far }));

    const tag = within(riskSection()).getByText("근거 부족");
    const bar = within(riskSection()).getByText("구역 안 위험도 등급별 면적");
    expect(tag.compareDocumentPosition(bar) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(screen.getAllByText("근거 부족")).toHaveLength(1);
  });

  it("그런 경고가 없는 구역에는 보이지 않는다", () => {
    serveFeatures("missing");
    renderDetails();

    expect(screen.queryByText("근거 부족")).not.toBeInTheDocument();
  });
});

describe("구역 결과: 관계 화면으로 가는 링크", () => {
  it("겹치는 유산, 주변 유산, 가장 가까운 유산에 그 유산의 링크를 둔다", async () => {
    serveFeatures("available");
    renderDetails();

    await screen.findAllByRole("link", { name: /관계 찾아보기$/ });
    expect(links().map((link) => [link.textContent, link.getAttribute("href"), rowName(link)])).toEqual([
      ["시험용 유산 1 관계 찾아보기", "/graph/#id=00000000000000001", "시험용 유산 1"],
      ["시험용 유산 2 관계 찾아보기", "/graph/#id=00000000000000002", "시험용 유산 2"],
      ["시험용 유산 1 관계 찾아보기", "/graph/#id=00000000000000001", "시험용 유산 1"],
    ]);
    for (const link of links()) expect(link).not.toHaveAttribute("target");
  });

  it("한 목록에 같은 유산이 구역 종류마다 있으면 한 번만 둔다", async () => {
    serveFeatures("available");
    const analysis = makeZoneAnalysis();
    const [overlap] = analysis.heritage.overlaps;
    renderDetails({
      ...analysis,
      heritage: { overlaps: [overlap!, { ...overlap!, zone: "protection" }], nearby: [], nearest: null },
    });

    await screen.findByRole("link", { name: "시험용 유산 1 관계 찾아보기" });
    expect(links()).toHaveLength(1);
  });

  it("관계 자료가 없으면 링크를 두지 않는다", async () => {
    const fetchMock = serveFeatures("missing");
    renderDetails();

    await waitFor(() => expect(fetchMock).toHaveBeenCalled());
    await act(async () => undefined);
    expect(links()).toEqual([]);
  });
});
