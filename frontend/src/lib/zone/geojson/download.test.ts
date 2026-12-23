import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { downloadFile } from "./download";

beforeEach(() => vi.useFakeTimers());
afterEach(() => vi.useRealTimers());

describe("파일 받기", () => {
  it("Blob을 a download로 받고, 만든 주소는 누른 뒤에 바로 지운다", async () => {
    const created = vi.fn<(blob: Blob) => string>(() => "blob:test/1");
    const revoked = vi.fn();
    vi.stubGlobal("URL", Object.assign(class extends URL {}, { createObjectURL: created, revokeObjectURL: revoked }));
    const clicked: { href: string; download: string; attached: boolean }[] = [];
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (this: HTMLAnchorElement) {
      clicked.push({ href: this.href, download: this.download, attached: this.isConnected });
    });

    downloadFile('{"type":"FeatureCollection"}', "chigis-zones-2026-12-25.geojson", "application/geo+json");

    expect(clicked).toEqual([{ href: "blob:test/1", download: "chigis-zones-2026-12-25.geojson", attached: true }]);
    const blob = created.mock.calls[0]![0];
    expect(blob.type).toBe("application/geo+json");
    expect(await blob.text()).toBe('{"type":"FeatureCollection"}');
    expect(document.querySelector("a[download]")).toBeNull();
    expect(revoked).not.toHaveBeenCalled();

    vi.runAllTimers();

    expect(revoked).toHaveBeenCalledExactlyOnceWith("blob:test/1");
  });
});
