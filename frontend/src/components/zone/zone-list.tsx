"use client";

import { useEffect, useId, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { Button } from "@/components/button";
import { Notice } from "@/components/ui";
import type { Bounds } from "@/lib/api";
import { useLanguage } from "@/lib/i18n/language";
import { mixedText } from "@/lib/i18n/mixed-text";
import { boundsOf } from "@/lib/zone/geometry";
import { zoneMessages } from "@/lib/zone/messages";
import { MAX_ZONES, isValidName, type ZoneRecord } from "@/lib/zone/record";
import { useZoneStore } from "@/lib/zone/store";
import { TextField } from "./field";
import { ZoneExportAll } from "./zone-export";

const messages = zoneMessages.list;

function RenameForm({ zone, onDone }: { zone: ZoneRecord; onDone: () => void }) {
  const id = useId();
  const draft = useZoneStore((state) => state.renaming?.draft ?? "");
  const setRenameDraft = useZoneStore((state) => state.setRenameDraft);
  const renameZone = useZoneStore((state) => state.renameZone);
  const cancelRename = useZoneStore((state) => state.cancelRename);
  const [tried, setTried] = useState(false);
  const form = useRef<HTMLFormElement>(null);

  useEffect(() => {
    const input = form.current?.querySelector("input");
    input?.focus();
    input?.select();
  }, []);

  function submit(event: FormEvent) {
    event.preventDefault();
    setTried(true);
    if (renameZone(zone.id, draft)) onDone();
  }

  function cancel() {
    cancelRename();
    onDone();
  }

  function onKeyDown(event: KeyboardEvent) {
    // 한글 입력 중의 Escape는 글자 조합을 취소하는 것이다.
    if (event.key !== "Escape" || event.nativeEvent.isComposing) return;
    event.preventDefault();
    cancel();
  }

  return (
    <form ref={form} onSubmit={submit} onKeyDown={onKeyDown} noValidate>
      <TextField
        id={id}
        label={messages.renameLabel}
        value={draft}
        onChange={setRenameDraft}
        error={tried && !isValidName(draft.trim()) ? messages.nameRule : undefined}
        inputMode="text"
      />
      <div className="mt-1 flex gap-1">
        <Button type="submit">{messages.save}</Button>
        <Button onClick={cancel}>{messages.cancel}</Button>
      </div>
    </form>
  );
}

type FocusTarget = "heading" | "rename" | "remove" | "confirmCancel";

export function ZoneList({
  onShowOnMap,
  canDraw,
}: {
  onShowOnMap: (bounds: Bounds) => void;
  canDraw: boolean;
}) {
  const language = useLanguage();
  const zones = useZoneStore((state) => state.zones);
  const selectedId = useZoneStore((state) => state.selectedId);
  const renamingId = useZoneStore((state) => state.renaming?.id ?? null);
  const storageLost = useZoneStore((state) => state.storageLost);
  const storageFailed = useZoneStore((state) => state.storageFailed);
  const selectZone = useZoneStore((state) => state.selectZone);
  const startRename = useZoneStore((state) => state.startRename);
  const removeZone = useZoneStore((state) => state.removeZone);
  const [confirmingId, setConfirmingId] = useState<string | null>(null);

  const heading = useRef<HTMLHeadingElement>(null);
  const renameButton = useRef<HTMLButtonElement>(null);
  const removeButton = useRef<HTMLButtonElement>(null);
  const confirmCancelButton = useRef<HTMLButtonElement>(null);
  const focusNext = useRef<FocusTarget | null>(null);

  // 누른 버튼이 사라지면 초점이 문서 처음으로 가므로, 이어서 쓸 곳으로 옮긴다.
  useEffect(() => {
    const target = focusNext.current;
    if (target === null) return;
    focusNext.current = null;
    const refs = { heading, rename: renameButton, remove: removeButton, confirmCancel: confirmCancelButton };
    refs[target].current?.focus();
  });

  function askRemove(id: string) {
    setConfirmingId(id);
    focusNext.current = "confirmCancel";
  }

  function keep() {
    setConfirmingId(null);
    focusNext.current = "remove";
  }

  function remove(id: string) {
    setConfirmingId(null);
    removeZone(id);
    focusNext.current = "heading";
  }

  return (
    <section>
      <div className="mb-1 flex items-baseline justify-between gap-2">
        <h3 ref={heading} tabIndex={-1} className="m-0 text-[14px] font-semibold">
          {messages.heading}
        </h3>
        {zones.length > 0 ? (
          <span className="text-[13px] text-ink-2">{messages.count(zones.length, MAX_ZONES)}</span>
        ) : null}
      </div>
      <p className="m-0 text-[13px] text-ink-2">{messages.storageNote}</p>
      {storageLost || storageFailed ? (
        <div className="mt-2 flex flex-col gap-1">
          {storageLost ? <Notice tone="warn">{messages.lost}</Notice> : null}
          {storageFailed ? <Notice tone="warn">{messages.saveFailed}</Notice> : null}
        </div>
      ) : null}
      {zones.length === 0 ? (
        <p className="m-0 mt-2">{canDraw ? messages.emptyWithDrawing : messages.empty}</p>
      ) : (
        <ul className="m-0 mt-2 list-none p-0">
          {zones.map((zone) => {
            const selected = zone.id === selectedId;
            return (
              <li key={zone.id} className="border-t border-line py-1 first:border-t-0">
                {renamingId === zone.id ? (
                  <RenameForm zone={zone} onDone={() => (focusNext.current = "rename")} />
                ) : (
                  <button
                    type="button"
                    aria-pressed={selected}
                    onClick={() => selectZone(zone.id)}
                    className="flex min-h-8 w-full cursor-pointer items-center rounded-[3px] border border-transparent px-2 py-1 text-left hover:bg-surface-2 aria-pressed:border-accent aria-pressed:bg-accent-soft aria-pressed:text-accent"
                  >
                    <span className="min-w-0 break-words">{mixedText(zone.name, language)}</span>
                  </button>
                )}
                {selected && renamingId !== zone.id ? (
                  confirmingId === zone.id ? (
                    <div className="mt-1" onKeyDown={(event) => event.key === "Escape" && keep()}>
                      <p className="m-0 mb-1">{messages.confirmRemove}</p>
                      <div className="flex gap-1">
                        <Button onClick={() => remove(zone.id)}>{messages.confirmYes}</Button>
                        <Button ref={confirmCancelButton} onClick={keep}>
                          {messages.cancel}
                        </Button>
                      </div>
                    </div>
                  ) : (
                    <div className="mt-1 flex flex-wrap gap-1">
                      <Button ref={renameButton} onClick={() => startRename(zone.id)}>
                        {messages.rename}
                      </Button>
                      <Button onClick={() => onShowOnMap(boundsOf(zone.geometry))}>{messages.show}</Button>
                      <Button ref={removeButton} onClick={() => askRemove(zone.id)}>
                        {messages.remove}
                      </Button>
                    </div>
                  )
                ) : null}
              </li>
            );
          })}
        </ul>
      )}
      {zones.length > 0 ? <ZoneExportAll /> : null}
    </section>
  );
}
