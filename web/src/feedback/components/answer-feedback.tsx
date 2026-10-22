import { ActionBarPrimitive, useAui } from "@assistant-ui/react";
import { ThumbsDownIcon, ThumbsUpIcon } from "lucide-react";
import { useState, type MouseEvent } from "react";

import { TooltipIconButton } from "@/components/assistant-ui/tooltip-icon-button";
import { Button } from "@/components/ui/button";
import { Popover, PopoverAnchor, PopoverContent } from "@/components/ui/popover";
import { cn } from "@/lib/utils";

import type { AnswerVote } from "../types/answer-vote.type";
import { encodeDetails } from "../utils/feedback-details.util";

import { ReasonBox } from "./reason-box";

export type AnswerFeedbackProps = {
  /** What the Person voted, or `undefined` for no vote. */
  vote: AnswerVote | undefined;
  /** The most characters a note may hold. */
  noteMaxLength: number;
  /** Whether the last change was refused by the host. */
  failed?: boolean;
  /** The Person took their vote back. */
  onClear: () => void;
};

/**
 * The thumbs under an answer, and the "What was wrong?" box a thumbs down opens.
 *
 * The thumbs are assistant-ui's own feedback buttons: a press reaches the runtime's feedback adapter, which keeps the
 * vote (see `FeedbackProvider`). What is added here is the box, which sends the picks and the note through the same
 * adapter, and taking a vote back by pressing the chosen thumb again. A thumb counts the moment it is pressed; the
 * box only adds to a thumbs down.
 */
export function AnswerFeedback({
  vote,
  noteMaxLength,
  failed = false,
  onClear,
}: AnswerFeedbackProps) {
  const aui = useAui();
  const [open, setOpen] = useState(false);

  // Pressing the thumb that is chosen takes the vote back instead of sending it again.
  const press = (rating: AnswerVote["rating"]) => (event: MouseEvent) => {
    if (vote?.rating === rating) {
      event.preventDefault();
      setOpen(false);
      onClear();
      return;
    }

    setOpen(rating === "down");
  };

  return (
    <div data-slot="answer-feedback" className="flex items-center gap-1">
      <ActionBarPrimitive.FeedbackPositive asChild onClick={press("up")}>
        <TooltipIconButton
          tooltip="Good answer"
          aria-pressed={vote?.rating === "up"}
          className={cn(vote?.rating === "up" && "bg-accent text-accent-foreground")}
        >
          <ThumbsUpIcon />
        </TooltipIconButton>
      </ActionBarPrimitive.FeedbackPositive>

      <Popover open={open} onOpenChange={setOpen}>
        <PopoverAnchor asChild>
          <span className="inline-flex">
            <ActionBarPrimitive.FeedbackNegative asChild onClick={press("down")}>
              <TooltipIconButton
                tooltip="Bad answer"
                aria-pressed={vote?.rating === "down"}
                className={cn(vote?.rating === "down" && "bg-accent text-accent-foreground")}
              >
                <ThumbsDownIcon />
              </TooltipIconButton>
            </ActionBarPrimitive.FeedbackNegative>
          </span>
        </PopoverAnchor>
        <PopoverContent align="start" className="w-80 p-4">
          <ReasonBox
            initial={vote?.rating === "down" ? vote : undefined}
            noteMaxLength={noteMaxLength}
            onSend={(reasons, note) => {
              setOpen(false);
              const comment = encodeDetails({ reasons, note });
              if (comment !== undefined)
                aui.message().submitFeedback({ type: "negative", comment });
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
