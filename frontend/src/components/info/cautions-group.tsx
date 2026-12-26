import { infoMessages } from "@/lib/info/messages";
import { messages } from "@/lib/messages";

/** "유의사항": 이 서비스가 하지 않는 일과, 쓰기 전에 알아야 할 것 */
export function CautionsGroup({ customBasemap }: { customBasemap: boolean }) {
  const text = infoMessages.cautions;
  const items = [
    ...messages.info.limits.items,
    text.consult,
    text.zoneStorage,
    text.addressPrivacy,
    customBasemap ? text.customBasemapTiles : text.basemapTiles,
  ];

  return (
    <ul className="m-0 list-disc space-y-1 pl-5">
      {items.map((item) => (
        <li key={item}>{item}</li>
      ))}
    </ul>
  );
}
