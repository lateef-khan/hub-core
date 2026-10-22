import { ThumbsDownIcon, ThumbsUpIcon } from "lucide-react";
import { useId, useState } from "react";

import { TooltipIconButton } from "@/components/assistant-ui/tooltip-icon-button";
import { Button } from "@/components/ui/button";
import { Popover, PopoverAnchor, PopoverContent } from "@/components/ui/popover";
import { cn } from "@/lib/utils";

import { FeedbackReasons } from "../feedback-reasons.constant";
import type { AnswerVote } from "../types/answer-vote.type";

export type AnswerFeedbackProps = {
  /** What the Person voted, or `undefined` for no vote. */
  vote: AnswerVote | undefined;
  /** The most characters a note may hold. */
  noteMaxLength: number;
  /** Whether the last change was refused by the host. */
  failed?: boolean;
  /** A thumb was chosen. */
  onRate: (rating: AnswerVote["rating"]) => void;
  /** The Person said what was wrong with a bad answer. */
  onDetails: (reasons: string[], note: string) => void;
  /** The Person took their vote back. */
  onClear: () => void;
};

/**
 * The thumbs under an answer, and the "What was wrong?" box a thumbs down opens.
 *
 * A thumb counts the moment it is pressed; the box only adds to a thumbs down. Pressing the thumb that is
 * already chosen takes the vote back.
 */
export function AnswerFeedback({
  vote,
  noteMaxLength,
  failed = false,
  onRate,
  onDetails,
  onClear,
}: AnswerFeedbackProps) {
  const [open, setOpen] = useState(false);

  const press = (rating: AnswerVote["rating"]) => {
    if (vote?.rating === rating) {
      setOpen(false);
      onClear();
      return;
    }

    onRate(rating);
    setOpen(rating === "down");
  };

  return (
    <div data-slot="answer-feedback" className="flex items-center gap-1">
      <TooltipIconButton
        tooltip="Good answer"
        aria-pressed={vote?.rating === "up"}
        className={cn(vote?.rating === "up" && "bg-accent text-accent-foreground")}
        onClick={() => press("up")}
      >
        <ThumbsUpIcon />
      </TooltipIconButton>

      <Popover open={open} onOpenChange={setOpen}>
        <PopoverAnchor asChild>
          <span className="inline-flex">
            <TooltipIconButton
              tooltip="Bad answer"
              aria-pressed={vote?.rating === "down"}
              className={cn(vote?.rating === "down" && "bg-accent text-accent-foreground")}
              onClick={() => press("down")}
            >
              <ThumbsDownIcon />
            </TooltipIconButton>
          </span>
        </PopoverAnchor>
        <PopoverContent align="start" className="w-80 p-4">
          <ReasonBox
            initial={vote?.rating === "down" ? vote : undefined}
            noteMaxLength={noteMaxLength}
            onSend={(reasons, note) => {
              setOpen(false);
              onDetails(reasons, note);
            }}
            onCancel={() => setOpen(false)}
          />
        </PopoverContent>
      </Popover>

      {vote?.rating === "down" && !open ? (
        <Button
          variant="link"
          size="xs"
          className="text-muted-foreground"
          onClick={() => setOpen(true)}
        >
          {vote.reasons.length > 0 || vote.note ? "Edit details" : "Add details"}
        </Button>
      ) : null}

      {failed ? (
        <span role="alert" className="text-destructive text-xs">
          Could not save your feedback.
        </span>
      ) : null}
    </div>
  );
}

type ReasonBoxProps = {
  initial: AnswerVote | undefined;
  noteMaxLength: number;
  onSend: (reasons: string[], note: string) => void;
  onCancel: () => void;
};

/** The quick picks and the free-text note under "What was wrong?". */
function ReasonBox({ initial, noteMaxLength, onSend, onCancel }: ReasonBoxProps) {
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

      <label htmlFor={noteId} className="sr-only">
        Tell us more
      </label>
      <textarea
        id={noteId}
        value={note}
        maxLength={noteMaxLength}
        rows={3}
        placeholder="Tell us more (optional)"
        onChange={(event) => setNote(event.target.value)}
        className="border-input bg-transparent placeholder:text-muted-foreground focus-visible:border-ring focus-visible:ring-ring/50 w-full resize-none rounded-md border px-3 py-2 text-sm shadow-xs outline-none focus-visible:ring-[3px]"
      />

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
