"use client";

import type { ComponentProps } from "react";
import { MessageCircleIcon, XIcon } from "lucide-react";
import { cn } from "@/shared/utils/cn.util";
import { field, floating, inkButton, mono } from "./surfaces";

/**
 * The bubble a host page shows in its corner, with an optional card above it.
 *
 * The card is what a launcher can offer before the thread exists — a greeting, some openers, a
 * button that starts the conversation. A launcher that opens straight into the chat has nothing to
 * put there, so `greeting` and `prompts` are optional and the card is skipped when both are empty.
 */
export function LauncherBubble({
  open = false,
  unread,
  bounceKey = 0,
  greeting,
  prompts,
  onToggle,
  onPick,
  onStart,
  className,
  ...props
}: Omit<
  ComponentProps<"div">,
  | "children"
  | "open"
  | "unread"
  | "bounceKey"
  | "greeting"
  | "prompts"
  | "onToggle"
  | "onPick"
  | "onStart"
> & {
  open?: boolean;
  unread: number;
  bounceKey?: number;
  greeting?: string;
  prompts?: readonly string[];
  onToggle?: () => void;
  onPick?: (prompt: string) => void;
  onStart?: () => void;
}) {
  const hasCard = Boolean(greeting) || (prompts?.length ?? 0) > 0;

  return (
    <div
      data-slot="launcher-bubble"
      className={cn("flex w-full max-w-[19rem] flex-col items-end gap-2.5", className)}

      {...props}
    >
      {open && hasCard && (
        <div
          className={cn(
            floating,
            "fade-in zoom-in-95 slide-in-from-bottom-2 animate-in flex w-full flex-col gap-3 rounded-[20px] p-4 duration-200",
          )}
        >
          <div className="flex flex-col gap-1">
            <span className="text-[13.5px] font-medium">{greeting}</span>
            <span className={cn(mono, "text-foreground/30")}>typically replies in a minute</span>
          </div>

          <div className="flex flex-col gap-1.5">
            {prompts?.map((prompt) => (
              <button
                key={prompt}
                type="button"
                onClick={() => onPick?.(prompt)}
                className={cn(
                  field,
                  "hover:bg-foreground/[0.07] text-foreground/70 rounded-xl px-3 py-2 text-start text-[13px] transition-colors",
                )}
              >
                {prompt}
              </button>
            ))}
          </div>

          <button
            type="button"
            onClick={onStart}
            className={cn(
              inkButton,
              "flex h-8 items-center justify-center rounded-full text-xs font-medium",
            )}
          >
            Start a conversation
          </button>
        </div>
      )}

      <button
        key={bounceKey}
        type="button"
        aria-expanded={open}
        aria-label={open ? "Close the assistant" : "Open the assistant"}
        onClick={onToggle}
        className={cn(
          inkButton,
          bounceKey > 0 && !open && "animate-bouncy-ball",
          "relative flex size-12 shrink-0 items-center justify-center rounded-full bg-primary text-primary-foreground",
        )}
      >
        <span className="grid">
          <MessageCircleIcon
            className={cn(
              "size-5 transition-[opacity,rotate] duration-200 [grid-area:1/1]",
              open && "rotate-90 opacity-0",
            )}
          />
          <XIcon
            className={cn(
              "size-5 transition-[opacity,rotate] duration-200 [grid-area:1/1]",
              !open && "-rotate-90 opacity-0",
            )}
          />
        </span>

        {unread > 0 && !open && (
          <span
            aria-hidden="true"
            className="bg-aui-success ring-background absolute -top-0.5 -right-0.5 size-3 rounded-full ring-2"
          />
        )}
      </button>
    </div>
  );
}
