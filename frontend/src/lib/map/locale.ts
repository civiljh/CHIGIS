import { messages } from "@/lib/messages.ko";

const text = messages.map;

/** MapLibre의 UI 문구를 한국어로 바꾼다. 키는 maplibre-gl의 기본 로캘 표와 같다. */
export const MAP_LOCALE: Record<string, string> = {
  "AttributionControl.ToggleAttribution": text.attributionToggle,
  "AttributionControl.MapFeedback": text.attributionFeedback,
  "FullscreenControl.Enter": text.fullscreenEnter,
  "FullscreenControl.Exit": text.fullscreenExit,
  "GeolocateControl.FindMyLocation": text.geolocate,
  "GeolocateControl.LocationNotAvailable": text.geolocateUnavailable,
  "LogoControl.Title": text.logo,
  "Map.Title": text.label,
  "Marker.Title": text.marker,
  "NavigationControl.ResetBearing": text.resetBearing,
  "NavigationControl.ZoomIn": text.zoomIn,
  "NavigationControl.ZoomOut": text.zoomOut,
  "Popup.Close": text.popupClose,
  "ScaleControl.Feet": text.unitFeet,
  "ScaleControl.Meters": text.unitMeters,
  "ScaleControl.Kilometers": text.unitKilometers,
  "ScaleControl.Miles": text.unitMiles,
  "ScaleControl.NauticalMiles": text.unitNauticalMiles,
  "GlobeControl.Enable": text.globeEnable,
  "GlobeControl.Disable": text.globeDisable,
  "TerrainControl.Enable": text.terrainEnable,
  "TerrainControl.Disable": text.terrainDisable,
  "CooperativeGesturesHandler.WindowsHelpText": text.gestureWindows,
  "CooperativeGesturesHandler.MacHelpText": text.gestureMac,
  "CooperativeGesturesHandler.MobileHelpText": text.gestureMobile,
};
