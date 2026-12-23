import type { ComponentProps } from "react";

type Variant = "secondary" | "primary" | "selected";

const BASE =
  "inline-flex h-8 shrink-0 cursor-pointer items-center justify-center whitespace-nowrap rounded-[3px] border px-3 text-[14px] font-medium disabled:cursor-not-allowed disabled:opacity-70";

const VARIANTS: Record<Variant, string> = {
  secondary: "border-line bg-surface text-ink hover:bg-surface-2",
  primary: "border-accent bg-accent text-surface hover:brightness-90",
  selected: "border-accent bg-accent-soft text-accent",
};

interface ButtonProps extends ComponentProps<"button"> {
  variant?: Variant;
}

/** accent 색은 선택된 상태와 주요 동작에만 쓴다. */
export function Button({ variant = "secondary", className, type = "button", ...rest }: ButtonProps) {
  return <button type={type} className={`${BASE} ${VARIANTS[variant]} ${className ?? ""}`} {...rest} />;
}
