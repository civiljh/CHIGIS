"use client";

/** 지우기처럼 되돌릴 수 없는 일을 그 자리에서 한 번 묻는다. 열리면 "취소"에 초점을 둔다. */
import { useEffect, useId, useRef } from "react";
import { Button } from "@/components/button";

interface ConfirmProps {
  message: string;
  confirmLabel: string;
  cancelLabel: string;
  onConfirm: () => void;
  onCancel: () => void;
}

export function Confirm({ message, confirmLabel, cancelLabel, onConfirm, onCancel }: ConfirmProps) {
  const messageId = useId();
  const cancel = useRef<HTMLButtonElement>(null);
  /** 묻기 전에 초점이 있던 단추. 취소하면 그리로 돌아간다. */
  const opener = useRef<HTMLElement | null>(null);

  useEffect(() => {
    if (!opener.current && document.activeElement instanceof HTMLElement) opener.current = document.activeElement;
    cancel.current?.focus();
  }, []);

  function close() {
    opener.current?.focus();
    onCancel();
  }

  return (
    <div
      role="group"
      aria-labelledby={messageId}
      onKeyDown={(event) => {
        if (event.key === "Escape") {
          event.preventDefault();
          close();
        }
      }}
      className="mt-1 rounded-[3px] border border-warn-ink/40 bg-warn-soft p-2 text-[13px] text-warn-ink"
    >
      <p id={messageId} className="m-0">
        {message}
      </p>
      <div className="mt-1 flex flex-wrap gap-1">
        <Button onClick={onConfirm}>{confirmLabel}</Button>
        <Button ref={cancel} onClick={close}>
          {cancelLabel}
        </Button>
      </div>
    </div>
  );
}
