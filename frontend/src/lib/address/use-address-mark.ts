/** 고른 주소의 표시를 지도에 넣는다. 찾는 칸이 감춰진 동안에도(그리는 중) 남도록 지도 화면에서 부른다. */
import { useEffect } from "react";
import { registerMapOverlay } from "@/lib/map/overlays";
import { AddressMarkLayer } from "./mark-layer";
import { useAddressStore } from "./store";

export function useAddressMark(): void {
  useEffect(() => {
    const layer = new AddressMarkLayer(useAddressStore.getState().choice?.match.place ?? null);
    const unregister = registerMapOverlay(layer);
    const unsubscribe = useAddressStore.subscribe((state) => layer.setPlace(state.choice?.match.place ?? null));
    return () => {
      unsubscribe();
      unregister();
    };
  }, []);
}
