export interface TileFailureTrackerOptions {
  /** 이 횟수만큼 연달아 실패하면 배경지도를 쓸 수 없다고 본다. */
  threshold?: number;
  /** 앞선 실패와 이 시간(ms)보다 떨어진 실패는 연달아 일어난 것으로 세지 않는다. */
  windowMs?: number;
  now?: () => number;
}

/**
 * 배경지도 타일 요청의 연속 실패를 센다. 성공이 한 번이라도 있으면 처음부터 다시 센다.
 * 한 번 임계에 도달하면 `reset()`하기 전까지 다시 알리지 않으므로, 안내가 반복해서 깜빡이지 않는다.
 */
export class TileFailureTracker {
  private readonly threshold: number;
  private readonly windowMs: number;
  private readonly now: () => number;
  private failureTimes: number[] = [];
  private isTripped = false;

  constructor(options: TileFailureTrackerOptions = {}) {
    const { threshold = 4, windowMs = 10_000, now = () => Date.now() } = options;
    if (!Number.isInteger(threshold) || threshold < 1) {
      throw new RangeError(`임계 횟수는 1 이상의 정수여야 합니다: ${threshold}`);
    }
    this.threshold = threshold;
    this.windowMs = windowMs;
    this.now = now;
  }

  get tripped(): boolean {
    return this.isTripped;
  }

  /** 실패를 기록한다. 임계에 처음 도달한 호출에서만 true를 돌려준다. */
  recordFailure(): boolean {
    const current = this.now();
    this.failureTimes = this.failureTimes.filter((time) => current - time <= this.windowMs);
    this.failureTimes.push(current);
    if (!this.isTripped && this.failureTimes.length >= this.threshold) {
      this.isTripped = true;
      return true;
    }
    return false;
  }

  /** 횟수를 세지 않고 곧바로 사용할 수 없다고 판단한다. 처음 멈춘 호출에서만 true를 돌려준다. */
  trip(): boolean {
    if (this.isTripped) return false;
    this.isTripped = true;
    return true;
  }

  recordSuccess(): void {
    this.failureTimes = [];
  }

  reset(): void {
    this.failureTimes = [];
    this.isTripped = false;
  }
}
