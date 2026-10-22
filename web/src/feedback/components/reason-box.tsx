import { useId, useState } from "react";

import { Button } from "@/components/ui/button";

import { FeedbackReasons } from "../feedback-reasons.constant";
import type { AnswerVote } from "../types/answer-vote.type";

export type ReasonBoxProps = {
  /** What was said before, to start from. */
  initial: AnswerVote | undefined;
  /** The most characters the note may hold. */
  noteMaxLength: number;
  onSend: (reasons: string[], note: string) => void;
  onCancel: () => void;
};

/** The quick picks and the free-text note under "What was wrong?". The note stops at the host's limit and shows how much is left. */
export function ReasonBox({ initial, noteMaxLength, onSend, onCancel }: ReasonBoxProps) {
  const [reasons, setReasons] = useState<string[]>([...(initial?.reasons ?? [])]);
  const [note, setNote] = useState(initial?.note ?? "");
  const noteId = useId();

  const toggle = (reason: string) =>
    setReasons((held) =>
      held.includes(reason) ? held.filter((r) => r !== reason) : [...held, reason],
    );

  return (
    <form
      aria-labelledby={`${noteId}-title`}
      className="flex flex-col gap-3"
      onSubmit={(event) => {
        event.preventDefault();
        onSend(reasons, note);
      }}
    >
      <p id={`${noteId}-title`} className="text-sm font-medium">
        What was wrong?
      </p>

      <div className="flex flex-wrap gap-1.5">
        {FeedbackReasons.map((reason) => (
          <Button
            key={reason}
            type="button"
            size="xs"
            variant={reasons.includes(reason) ? "default" : "outline"}
            aria-pressed={reasons.includes(reason)}
            onClick={() => toggle(reason)}
          >
            {reason}
          </Button>
        ))}
      </div>

      <div className="flex flex-col gap-1">
        <label htmlFor={noteId} className="sr-only">
          Tell us more
        </label>
        <textarea
          id={noteId}
          value={note}
          maxLength={noteMaxLength}
          rows={3}
          placeholder="Tell us more (optional)"
          onChange={(event) => setNote(event.target.value.slice(0, noteMaxLength))}
          className="border-input bg-transparent placeholder:text-muted-foreground focus-visible:border-ring focus-visible:ring-ring/50 w-full resize-none rounded-md border px-3 py-2 text-sm shadow-xs outline-none focus-visible:ring-[3px]"
        />
        <p
          data-slot="note-counter"
          aria-live="polite"
          className={
            note.length >= noteMaxLength
              ? "text-destructive self-end text-xs"
              : "text-muted-foreground self-end text-xs"
          }
        >
          {note.length} / {noteMaxLength}
        </p>
      </div>

      <div className="flex justify-end gap-2">
        <Button type="button" size="sm" variant="ghost" onClick={onCancel}>
          Cancel
        </Button>
        <Button type="submit" size="sm">
          Send
        </Button>
      </div>
    </form>
  );
}
