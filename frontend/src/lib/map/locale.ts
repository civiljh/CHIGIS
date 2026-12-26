import { messages } from "@/lib/messages";

const text = messages.map;

/** maplibre-gl의 기본 로캘 표와 같은 키와, 그 문구의 이름 */
const KEYS = {
  "AttributionControl.ToggleAttribution": "attributionToggle",
  "AttributionControl.MapFeedback": "attributionFeedback",
  "FullscreenControl.Enter": "fullscreenEnter",
  "FullscreenControl.Exit": "fullscreenExit",
  "GeolocateControl.FindMyLocation": "geolocate",
  "GeolocateControl.LocationNotAvailable": "geolocateUnavailable",
  "LogoControl.Title": "logo",
  "Map.Title": "label",
  "Marker.Title": "marker",
  "NavigationControl.ResetBearing": "resetBearing",
  "NavigationControl.ZoomIn": "zoomIn",
  "NavigationControl.ZoomOut": "zoomOut",
  "Popup.Close": "popupClose",
  "ScaleControl.Feet": "unitFeet",
  "ScaleControl.Meters": "unitMeters",
  "ScaleControl.Kilometers": "unitKilometers",
  "ScaleControl.Miles": "unitMiles",
  "ScaleControl.NauticalMiles": "unitNauticalMiles",
  "GlobeControl.Enable": "globeEnable",
  "GlobeControl.Disable": "globeDisable",
  "TerrainControl.Enable": "terrainEnable",
  "TerrainControl.Disable": "terrainDisable",
  "CooperativeGesturesHandler.WindowsHelpText": "gestureWindows",
  "CooperativeGesturesHandler.MacHelpText": "gestureMac",
  "CooperativeGesturesHandler.MobileHelpText": "gestureMobile",
} as const satisfies Record<string, keyof typeof text>;

/** MapLibre의 UI 문구. 값은 읽는 순간의 언어로 준다(MapLibre는 지도를 만들 때 읽어 간다). */
export const MAP_LOCALE: Record<string, string> = Object.defineProperties(
  {} as Record<string, string>,
  Object.fromEntries(
    Object.entries(KEYS).map(([key, name]) => [key, { enumerable: true, get: () => text[name] }]),
  ),
);
