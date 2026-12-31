"use client";

/**
 * 이름 칸. 쓸 수 있는 이름(1–50자)이 될 때마다 앞뒤 빈칸을 떼어 저장하고, 비우거나 넘치면 저장하지 않고
 * 까닭을 적는다. 칸을 떠나면 저장된 이름을 다시 보인다.
 */
import { useState } from "react";
import { TextField } from "@/components/zone/field";
import { alternativeMessages as text } from "@/lib/alternatives/messages";
import { isValidName } from "@/lib/zone/record";

interface NameFieldProps {
  id: string;
  label: string;
  value: string;
  onCommit: (name: string) => void;
}

export function NameField({ id, label, value, onCommit }: NameFieldProps) {
  const [draft, setDraft] = useState<string | null>(null);
  const shown = draft ?? value;
  return (
    <div onBlur={() => setDraft(null)}>
      <TextField
        id={id}
        label={label}
        value={shown}
        inputMode="text"
        error={isValidName(shown) ? undefined : text.plan.nameRule}
        onChange={(next) => {
          setDraft(next);
          if (isValidName(next)) onCommit(next.trim());
        }}
      />
    </div>
  );
}
