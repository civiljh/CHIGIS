import { AnalysisControls } from "@/components/analysis-controls";
import { HistoryControls } from "@/components/histmap/history-controls";
import { ReferenceControls } from "@/components/reference-controls";
import { SidePanel } from "@/components/side-panel";
import { messages } from "@/lib/messages";
import { useMapStore, type BasemapChoice } from "@/lib/store";

interface LayersPanelProps {
  open: boolean;
  explicit: boolean;
  onClose: () => void;
}

const OPTIONS = [
  { value: "standard", label: "basemapStandard", hint: "basemapStandardHint" },
  { value: "none", label: "basemapNone", hint: "basemapNoneHint" },
] as const satisfies readonly { value: BasemapChoice; label: string; hint: string }[];

export function LayersPanel({ open, explicit, onClose }: LayersPanelProps) {
  const basemap = useMapStore((state) => state.basemap);
  const setBasemap = useMapStore((state) => state.setBasemap);

  return (
    <SidePanel
      id="layers"
      side="left"
      title={messages.layers.title}
      open={open}
      explicit={explicit}
      onClose={onClose}
    >
      <AnalysisControls />
      <ReferenceControls />
      <HistoryControls />
      <fieldset className="m-0 min-w-0 border-0 p-0">
        <legend className="mb-2 p-0 text-[14px] font-semibold">{messages.layers.basemapLegend}</legend>
        <div className="flex flex-col gap-2">
          {OPTIONS.map((option) => (
            <label
              key={option.value}
              className="flex cursor-pointer items-start gap-2 rounded-[3px] border border-line px-2 py-2 has-[:checked]:border-accent has-[:checked]:bg-accent-soft"
            >
              <input
                type="radio"
                name="basemap"
                value={option.value}
                checked={basemap === option.value}
                onChange={() => setBasemap(option.value)}
                className="mt-1 size-4 shrink-0 accent-accent"
              />
              <span className="min-w-0">
                <span className="block font-medium">{messages.layers[option.label]}</span>
                <span className="block text-ink-2">{messages.layers[option.hint]}</span>
              </span>
            </label>
          ))}
        </div>
      </fieldset>
    </SidePanel>
  );
}
