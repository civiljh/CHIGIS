import type { ComponentProps, ReactNode } from "react";

interface FieldProps {
  id: string;
  label: string;
  error?: string | undefined;
  /** 이 칸만의 보충 설명 */
  note?: ReactNode;
  /** 여러 칸이 함께 쓰는 설명의 ID */
  describedBy?: string;
}

const CONTROL =
  "mt-0.5 h-8 w-full rounded-[3px] border border-line bg-surface px-2 text-[14px] aria-invalid:border-warn-ink";

function describe({ id, error, note, describedBy }: FieldProps): string | undefined {
  return [error ? `${id}-error` : null, note ? `${id}-note` : null, describedBy].filter(Boolean).join(" ") || undefined;
}

function Frame({ id, label, error, note, children }: FieldProps & { children: ReactNode }) {
  return (
    <div className="min-w-0">
      <label htmlFor={id} className="block text-[13px] text-ink-2">
        {label}
      </label>
      {children}
      {error ? (
        <p id={`${id}-error`} className="m-0 mt-0.5 text-[13px] text-warn-ink">
          {error}
        </p>
      ) : null}
      {note ? (
        <p id={`${id}-note`} className="m-0 mt-0.5 text-[13px] text-ink-2">
          {note}
        </p>
      ) : null}
    </div>
  );
}

type InputProps = FieldProps &
  Pick<ComponentProps<"input">, "inputMode"> & { value: string; onChange: (value: string) => void };

/** "12,000"처럼 쉼표를 넣을 수 있어야 해서 `type="number"`를 쓰지 않는다. */
export function TextField({ value, onChange, inputMode = "decimal", ...field }: InputProps) {
  return (
    <Frame {...field}>
      <input
        id={field.id}
        type="text"
        inputMode={inputMode}
        autoComplete="off"
        value={value}
        onChange={(event) => onChange(event.target.value)}
        aria-invalid={field.error ? true : undefined}
        aria-describedby={describe(field)}
        className={CONTROL}
      />
    </Frame>
  );
}

type SelectProps = FieldProps & { value: string; onChange: (value: string) => void; children: ReactNode };

export function SelectField({ value, onChange, children, ...field }: SelectProps) {
  return (
    <Frame {...field}>
      <select
        id={field.id}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        aria-invalid={field.error ? true : undefined}
        aria-describedby={describe(field)}
        className={CONTROL}
      >
        {children}
      </select>
    </Frame>
  );
}
