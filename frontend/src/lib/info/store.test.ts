import { beforeEach, describe, expect, it } from "vitest";
import { initialInfoState, useInfoStore } from "./store";

beforeEach(() => {
  useInfoStore.setState(initialInfoState);
});

describe("정보 패널의 상태", () => {
  it("묶음은 하나씩 펴고 접는다", () => {
    useInfoStore.getState().setOpen("guide", false);
    useInfoStore.getState().setOpen("map", true);

    expect(useInfoStore.getState().open).toEqual({
      guide: false,
      cautions: false,
      limits: false,
      map: true,
      sources: false,
    });
  });
});
