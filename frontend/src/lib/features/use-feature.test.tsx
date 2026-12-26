import { act, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { FeatureName } from "@/lib/api/features";
import { resetFeatures, showsFeature, useFeature } from "@/lib/features/use-feature";
import { jsonResponse, stubFetch } from "@/test-utils/fetch";

const ROUTE = "/api/v1/features";
const BODY = { georef: "available", graph: "broken", oldmap: "missing", embedding: "available" };

function Probe({ name }: { name: FeatureName }) {
  return <p data-testid={name}>{useFeature(name)}</p>;
}

const show = (...names: FeatureName[]) =>
  render(
    <>
      {names.map((name) => (
        <Probe key={name} name={name} />
      ))}
    </>,
  );

beforeEach(() => resetFeatures());

/** 응답 본문까지 읽은 뒤에 상태가 바뀌므로 그때까지 기다린다. */
const shows = (name: FeatureName, state: string) =>
  waitFor(() => expect(screen.getByTestId(name)).toHaveTextContent(state));

describe("useFeature", () => {
  it("받기 전에는 unknown이고 받으면 기능마다의 상태다", async () => {
    let finish: (response: Response) => void = () => undefined;
    stubFetch({ [ROUTE]: () => new Promise<Response>((resolve) => (finish = resolve)) });
    show("graph", "oldmap");
    expect(screen.getByTestId("graph")).toHaveTextContent("unknown");

    await act(async () => finish(jsonResponse(BODY)));
    await shows("graph", "broken");
    expect(screen.getByTestId("oldmap")).toHaveTextContent("missing");
  });

  it("여러 곳에서 써도, 다시 그려도 한 번만 요청한다", async () => {
    const fetchMock = stubFetch({ [ROUTE]: () => jsonResponse(BODY) });
    const first = show("graph", "georef", "embedding");
    await shows("graph", "broken");
    first.unmount();
    show("graph");
    await act(async () => undefined);

    expect(screen.getByTestId("graph")).toHaveTextContent("broken");
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("처음 쓴 화면이 닫혀도 요청을 끊지 않는다", async () => {
    let finish: (response: Response) => void = () => undefined;
    stubFetch({ [ROUTE]: () => new Promise<Response>((resolve) => (finish = resolve)) });
    show("graph").unmount();
    show("graph");

    await act(async () => finish(jsonResponse(BODY)));
    await shows("graph", "broken");
  });

  it("받지 못하면 unknown으로 남고 다시 요청하지 않는다", async () => {
    const fetchMock = stubFetch({});
    const errors = vi.spyOn(console, "error").mockImplementation(() => undefined);
    const first = show("graph");
    await act(async () => undefined);
    first.unmount();
    show("graph");
    await act(async () => undefined);

    expect(screen.getByTestId("graph")).toHaveTextContent("unknown");
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(errors).not.toHaveBeenCalled();
  });

  it("만들지 않은 서버(404)면 missing이다", async () => {
    stubFetch({ [ROUTE]: () => jsonResponse({}, { status: 404 }) });
    show("graph");
    expect(await screen.findByText("missing")).toBeInTheDocument();
  });
});

describe("showsFeature", () => {
  it("결과가 있거나 깨졌을 때만 링크를 보인다", () => {
    expect([showsFeature("available"), showsFeature("broken")]).toEqual([true, true]);
    expect([showsFeature("missing"), showsFeature("unknown")]).toEqual([false, false]);
  });
});
