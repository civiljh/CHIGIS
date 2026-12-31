"use client";

/**
 * 대안에 담을 지도의 구역 고르기. 계획이나 대안을 만들 때 쓴다. 지도에 구역이 없으면 지도로 가는 링크를 둔다.
 */
import { useEffect, useId, useRef, useState, type FormEvent } from "react";
import { Button } from "@/components/button";
import { InternalLink } from "@/components/ui";
import { alternativeMessages as text } from "@/lib/alternatives/messages";
import { MAX_ALTERNATIVE_ZONES } from "@/lib/alternatives/model";
import { useLanguage } from "@/lib/i18n/language";
import { mixedText } from "@/lib/i18n/mixed-text";
import type { ZoneRecord } from "@/lib/zone/record";

interface ZoneChooserProps {
  /** 지도에 만든 구역 */
  zones: readonly ZoneRecord[];
  submitLabel: string;
  onSubmit: (zones: ZoneRecord[]) => void;
  /** 없으면 "취소"를 두지 않는다(계획이 하나도 없을 때). */
  onCancel?: (() => void) | undefined;
  /** 단추를 눌러 연 것이면 첫 칸으로 초점을 옮긴다. */
  autoFocus?: boolean;
}

export function ZoneChooser({ zones, submitLabel, onSubmit, onCancel, autoFocus = false }: ZoneChooserProps) {
  const language = useLanguage();
  const [chosen, setChosen] = useState<ReadonlySet<string>>(new Set());
  const [missing, setMissing] = useState(false);
  const errorId = useId();
  const form = useRef<HTMLFormElement>(null);
  // 고른 뒤에 지운 구역은 세지 않는다.
  const selected = zones.filter((zone) => chosen.has(zone.id));
  const full = selected.length >= MAX_ALTERNATIVE_ZONES;

  useEffect(() => {
    if (autoFocus) form.current?.querySelector<HTMLElement>("input, a, button")?.focus();
  }, [autoFocus]);

  function toggle(id: string) {
    setMissing(false);
    setChosen((current) => {
      const next = new Set(current);
      if (!next.delete(id)) next.add(id);
      return next;
    });
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    if (selected.length === 0) setMissing(true);
    else onSubmit(selected);
  }

  return (
    <form ref={form} onSubmit={submit} noValidate className="mt-2 rounded-[3px] border border-line bg-surface p-3">
      {zones.length === 0 ? (
        <>
          <p className="m-0">{text.plan.noZones}</p>
          <p className="m-0 mt-1">
            <InternalLink href="/">{text.plan.toMap}</InternalLink>
          </p>
        </>
      ) : (
        <fieldset className="m-0 min-w-0 border-0 p-0">
          <legend className="mb-1 p-0 font-semibold">{text.chooser.legend(MAX_ALTERNATIVE_ZONES)}</legend>
          <ul className="m-0 grid list-none gap-x-4 p-0 sm:grid-cols-2 lg:grid-cols-3">
            {zones.map((zone) => (
              <li key={zone.id} className="min-w-0">
                <label className="flex min-h-8 cursor-pointer items-start gap-2 py-1.5 has-[:disabled]:cursor-not-allowed">
                  <input
                    type="checkbox"
                    checked={chosen.has(zone.id)}
                    disabled={full && !chosen.has(zone.id)}
                    onChange={() => toggle(zone.id)}
                    aria-describedby={missing ? errorId : undefined}
                    className="mt-0.5 size-4 shrink-0 accent-accent"
                  />
                  <span className="min-w-0 wrap-anywhere">{mixedText(zone.name, language)}</span>
                </label>
              </li>
            ))}
          </ul>
        </fieldset>
      )}
      {missing ? (
        <p id={errorId} role="alert" className="m-0 mt-1 text-[13px] text-warn-ink">
          {text.chooser.noneChosen}
        </p>
      ) : null}
      <div className="mt-2 flex flex-wrap gap-1">
        {zones.length > 0 ? (
          <Button type="submit" variant="primary">
            {submitLabel}
          </Button>
        ) : null}
        {onCancel ? <Button onClick={onCancel}>{text.chooser.cancel}</Button> : null}
      </div>
    </form>
  );
}
