"use client";

/**
 * 지도 위쪽의 그리기·편집 안내와 버튼. 지도에 얹지 않아 지도의 알림이나 출처 표기와 겹치지 않는다.
 * 끝난 뒤의 알림은 화면 읽기 프로그램에만 읽어 준다.
 */
import { Button } from "@/components/button";
import { useLanguage } from "@/lib/i18n/language";
import { mixedText } from "@/lib/i18n/mixed-text";
import { drawSentence, useDrawStore } from "@/lib/zone/draw-store";
import { zoneMessages } from "@/lib/zone/messages";

const messages = zoneMessages.drawing;

interface DrawingBarProps {
  onFinish: () => void;
  onCancel: () => void;
  onSetDeleting: (deleting: boolean) => void;
  onDismiss: () => void;
}

export function DrawingBar({ onFinish, onCancel, onSetDeleting, onDismiss }: DrawingBarProps) {
  const language = useLanguage();
  const session = useDrawStore((state) => state.session);
  const notice = useDrawStore((state) => state.problem ?? state.failure);
  const failed = useDrawStore((state) => state.failure !== null);
  const announcement = useDrawStore((state) => state.announcement);
  const editing = session?.type === "edit" ? session : null;
  const hint =
    session?.type === "draw" ? messages.hints[session.shape] : editing && messages.hints[editing.deleting ? "delete" : "edit"];

  return (
    <>
      <p role="status" className="sr-only">
        <span key={announcement.id}>{mixedText(drawSentence(announcement.note), language)}</span>
      </p>
      {session || failed ? (
        <section
          aria-label={messages.bar}
          className="flex shrink-0 flex-wrap items-center gap-x-3 gap-y-1 border-b border-line bg-surface px-3 py-2 text-[13px]"
        >
          {hint ? <p className="m-0 min-w-0 flex-1 basis-64">{hint}</p> : null}
          <div className="ml-auto flex shrink-0 gap-1">
            {session?.type === "draw" && session.shape === "polygon" ? (
              <Button variant="primary" onClick={onFinish}>
                {messages.finish}
              </Button>
            ) : null}
            {editing ? (
              <>
                <Button variant="primary" onClick={onFinish}>
                  {messages.save}
                </Button>
                <Button
                  variant={editing.deleting ? "selected" : "secondary"}
                  aria-pressed={editing.deleting}
                  onClick={() => onSetDeleting(!editing.deleting)}
                >
                  {messages.deleteVertex}
                </Button>
              </>
            ) : null}
            {session ? (
              <Button onClick={onCancel}>{messages.cancel}</Button>
            ) : (
              <Button onClick={onDismiss}>{messages.dismiss}</Button>
            )}
          </div>
          {notice ? <p className="m-0 basis-full font-medium text-warn-ink">{mixedText(drawSentence(notice), language)}</p> : null}
        </section>
      ) : null}
    </>
  );
}
