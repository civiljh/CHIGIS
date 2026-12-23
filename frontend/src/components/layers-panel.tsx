import { AnalysisControls } from "@/components/analysis-controls";
import { HistoryControls } from "@/components/histmap/history-controls";
import { ReferenceControls } from "@/components/reference-controls";
import { SidePanel } from "@/components/side-panel";
import { messages } from "@/lib/messages.ko";
import { useMapStore, type BasemapChoice } from "@/lib/store";

interface LayersPanelProps {
  open: boolean;
  explicit: boolean;
  onClose: () => void;
}

const OPTIONS: { value: BasemapChoice; label: string; hint: string }[] = [
  {
    value: "standard",
    label: messages.layers.basemapStandard,
    hint: messages.layers.basemapStandardHint,
  },
  { value: "none", label: messages.layers.basemapNone, hint: messages.layers.basemapNoneHint },
];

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
                <span className="block font-medium">{option.label}</span>
                <span className="block text-ink-2">{option.hint}</span>
              </span>
            </label>
          ))}
        </div>
      </fieldset>
    </SidePanel>
  );
}
