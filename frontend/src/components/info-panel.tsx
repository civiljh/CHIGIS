import { InfoContent } from "@/components/info/info-content";
import { SidePanel } from "@/components/side-panel";
import { BASEMAP_STYLE_URL } from "@/lib/map/config";
import { messages } from "@/lib/messages";

interface InfoPanelProps {
  open: boolean;
  explicit: boolean;
  onClose: () => void;
  /** 화면에 쓰는 배경지도 스타일 주소. 기본 주소가 아니면 출처 설명을 일반 문구로 바꾼다. */
  styleUrl?: string;
}

export function InfoPanel({ open, explicit, onClose, styleUrl = BASEMAP_STYLE_URL }: InfoPanelProps) {
  return (
    <SidePanel id="info" side="right" title={messages.info.title} open={open} explicit={explicit} onClose={onClose}>
      <InfoContent styleUrl={styleUrl} />
    </SidePanel>
  );
}
