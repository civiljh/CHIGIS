import type { MissingInput } from "@/lib/api";
import { evidenceMessages } from "@/lib/cell-evidence/messages.ko";

export function MissingInputs({ items }: { items: readonly MissingInput[] }) {
  const messages = evidenceMessages.missing;
  if (items.length === 0) return <p className="m-0">{messages.empty}</p>;

  return (
    <>
      <ul className="m-0 list-disc pl-5">
        {items.map((item) => (
          <li key={item.key}>{item.name}</li>
        ))}
      </ul>
      <p className="m-0 mt-1 text-[13px]">{messages.note}</p>
    </>
  );
}
