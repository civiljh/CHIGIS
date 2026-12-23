import { describe, expect, it } from "vitest";
import { MAP_LOCALE } from "@/lib/map/locale";

describe("MAP_LOCALE", () => {
  it("확대·축소 버튼 이름은 한국어이다", () => {
    expect(MAP_LOCALE["NavigationControl.ZoomIn"]).toBe("확대");
    expect(MAP_LOCALE["NavigationControl.ZoomOut"]).toBe("축소");
  });

  it("지도 이름이 경주시 지도이다", () => {
    expect(MAP_LOCALE["Map.Title"]).toBe("경주시 지도");
  });

  it("축척 막대 단위는 미터와 킬로미터이다", () => {
    expect(MAP_LOCALE["ScaleControl.Meters"]).toBe("m");
    expect(MAP_LOCALE["ScaleControl.Kilometers"]).toBe("km");
  });

  it("MapLibre 기본 로캘의 모든 키를 덮어쓴다", () => {
    // maplibre-gl 6.22.0 default_locale.ts의 키 목록
    const defaultKeys = [
      "AttributionControl.ToggleAttribution",
      "AttributionControl.MapFeedback",
      "FullscreenControl.Enter",
      "FullscreenControl.Exit",
      "GeolocateControl.FindMyLocation",
      "GeolocateControl.LocationNotAvailable",
      "LogoControl.Title",
      "Map.Title",
      "Marker.Title",
      "NavigationControl.ResetBearing",
      "NavigationControl.ZoomIn",
      "NavigationControl.ZoomOut",
      "Popup.Close",
      "ScaleControl.Feet",
      "ScaleControl.Meters",
      "ScaleControl.Kilometers",
      "ScaleControl.Miles",
      "ScaleControl.NauticalMiles",
      "GlobeControl.Enable",
      "GlobeControl.Disable",
      "TerrainControl.Enable",
      "TerrainControl.Disable",
      "CooperativeGesturesHandler.WindowsHelpText",
      "CooperativeGesturesHandler.MacHelpText",
      "CooperativeGesturesHandler.MobileHelpText",
    ];

    expect(Object.keys(MAP_LOCALE).sort()).toEqual([...defaultKeys].sort());
  });

  it("영어 문장이 남아 있지 않다(단위 약어 제외)", () => {
    const units = new Set(["m", "km", "ft", "mi"]);
    for (const [key, value] of Object.entries(MAP_LOCALE)) {
      if (units.has(value)) continue;
      expect(value, key).toMatch(/[가-힣]/);
    }
  });
});
