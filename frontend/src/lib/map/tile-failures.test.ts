import { describe, expect, it } from "vitest";
import { TileFailureTracker } from "@/lib/map/tile-failures";

function trackerWithClock(options: { threshold?: number; windowMs?: number } = {}) {
  let time = 0;
  const tracker = new TileFailureTracker({ ...options, now: () => time });
  return {
    tracker,
    advance(ms: number) {
      time += ms;
    },
  };
}

describe("TileFailureTracker", () => {
  it("기본값은 10초 안에 4번 연속 실패하는 것이다", () => {
    const { tracker } = trackerWithClock();

    expect([1, 2, 3].map(() => tracker.recordFailure())).toEqual([false, false, false]);
    expect(tracker.recordFailure()).toBe(true);
  });

  it("임계 횟수에 도달한 순간에만 true를 돌려준다", () => {
    const { tracker } = trackerWithClock({ threshold: 3 });

    expect([1, 2, 3, 4, 5].map(() => tracker.recordFailure())).toEqual([
      false,
      false,
      true,
      false,
      false,
    ]);
    expect(tracker.tripped).toBe(true);
  });

  it("성공이 한 번 끼면 횟수를 처음부터 센다", () => {
    const { tracker } = trackerWithClock({ threshold: 3 });

    tracker.recordFailure();
    tracker.recordFailure();
    tracker.recordSuccess();

    expect(tracker.recordFailure()).toBe(false);
    expect(tracker.recordFailure()).toBe(false);
    expect(tracker.recordFailure()).toBe(true);
  });

  it("제한 시간보다 오래된 실패는 세지 않는다", () => {
    const { tracker, advance } = trackerWithClock({ threshold: 3, windowMs: 1000 });

    tracker.recordFailure();
    tracker.recordFailure();
    advance(1001);

    expect(tracker.recordFailure()).toBe(false);
    expect(tracker.tripped).toBe(false);
  });

  it("제한 시간 경계(정확히 windowMs)의 실패는 아직 센다", () => {
    const { tracker, advance } = trackerWithClock({ threshold: 2, windowMs: 1000 });

    tracker.recordFailure();
    advance(1000);

    expect(tracker.recordFailure()).toBe(true);
  });

  it("한 번 멈춘 뒤에는 성공이 와도 되돌아가지 않고, reset하면 다시 센다", () => {
    const { tracker } = trackerWithClock({ threshold: 2 });
    tracker.recordFailure();
    tracker.recordFailure();

    tracker.recordSuccess();
    expect(tracker.tripped).toBe(true);

    tracker.reset();
    expect(tracker.tripped).toBe(false);
    expect(tracker.recordFailure()).toBe(false);
    expect(tracker.recordFailure()).toBe(true);
  });

  it("trip은 횟수와 상관없이 곧바로 멈추고, 처음 한 번만 true를 돌려준다", () => {
    const { tracker } = trackerWithClock();

    expect(tracker.trip()).toBe(true);
    expect(tracker.tripped).toBe(true);
    expect(tracker.trip()).toBe(false);
    expect(tracker.recordFailure()).toBe(false);
  });

  it("임계 횟수가 1 미만이면 RangeError", () => {
    expect(() => new TileFailureTracker({ threshold: 0 })).toThrow(RangeError);
  });
});
