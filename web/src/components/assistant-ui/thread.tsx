"use client";

import {
  ComposerAddAttachment,
  ComposerAttachments,
  UserMessageAttachments,
} from "@/components/assistant-ui/attachment";
import { ComposerDraft } from "@/components/assistant-ui/draft";
import {
  AgentCoreFileUI,
  isPicture,
  SourcePart,
  type AgentCoreSource,
} from "@/components/assistant-ui/elements/agentcore-parts";
import { CompactionNoteUI } from "@/components/assistant-ui/elements/compaction-note";
import { DayDivider } from "@/components/assistant-ui/elements/day-separator";
import { ErrorState } from "@/components/assistant-ui/elements/error-state";
import { MessageTiming as MessageTimingStats } from "@/components/assistant-ui/elements/message-timing";
import { Sources, type Source } from "@/components/assistant-ui/elements/sources";
import { StoppedRun } from "@/components/assistant-ui/elements/stopped-run";
import { TypingIndicator } from "@/components/assistant-ui/elements/typing-indicator";
import { FileLinkScope } from "@/threads/components/file-link-scope";
import { File } from "@/components/assistant-ui/file";
import { ThreadFollowupSuggestions } from "@/components/assistant-ui/follow-up-suggestions";
import { Image } from "@/components/assistant-ui/image";
import { MarkdownText } from "@/components/assistant-ui/markdown-text";
import { OpenUIAssistantMessagePart as OpenUIAssistantMessage } from "@/components/assistant-ui/openui-message";
import {
  Reasoning,
  ReasoningContent,
  ReasoningRoot,
  ReasoningText,
  ReasoningTrigger,
} from "@/components/assistant-ui/reasoning";
import { Regenerate } from "@/components/assistant-ui/regenerate";
import {
  AssistantNameContext,
  MessageSpeaker,
  TranscriptModeContext,
  useSpeaker,
} from "@/components/assistant-ui/speaker";
import { ToolFallback } from "@/components/assistant-ui/tool-fallback";
import {
  ToolGroupContent,
  ToolGroupRoot,
  ToolGroupTrigger,
} from "@/components/assistant-ui/tool-group";
import { TooltipIconButton } from "@/components/assistant-ui/tooltip-icon-button";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import {
  ThreadMessageList,
  type ThreadMessageListHandle,
} from "@/components/assistant-ui/ThreadMessageList";
import type { OlderMessagesSource } from "@/shared/types/older-messages-source.type";
import { isUntimed } from "@/shared/utils/turns.util";
import { useMeasuredHeight } from "@/shared/hooks/use-measured-height";
import { cn } from "@/lib/utils";
import { useActionBarReload } from "@assistant-ui/core/react";
import { useAgUiInterrupts, useAgUiSteerAway } from "@assistant-ui/react-ag-ui";
import {
  ActionBarMorePrimitive,
  ActionBarPrimitive,
  AuiIf,
  ComposerPrimitive,
  groupPartByType,
  MessagePrimitive,
  SuggestionPrimitive,
  ThreadPrimitive,
  useAui,
  useAuiState,
  useMessageTiming,
  type AssistantState,
  type FileMessagePartComponent,
  type ImageMessagePartComponent,
  type PartProviderMetadata,
  type PartState,
  type ToolCallMessagePartComponent,
} from "@assistant-ui/react";
import {
  ArrowDownIcon,
  ArrowUpIcon,
  CheckIcon,
  CopyIcon,
  DownloadIcon,
  MicIcon,
  MoreHorizontalIcon,
  PencilIcon,
  SquareIcon,
} from "lucide-react";
import {
  createContext,
  useContext,
  useRef,
  useState,
  type ComponentType,
  type FC,
  type PropsWithChildren,
} from "react";

export type ThreadGroupPart = MessagePrimitive.GroupedParts.GroupPart;

export type ThreadComponents = {
  AssistantMessage?: ComponentType | undefined;
  Welcome?: ComponentType | undefined;
  OpenUI?: ComponentType | undefined;
  ToolFallback?: ToolCallMessagePartComponent | undefined;
  ToolGroup?: ComponentType<PropsWithChildren<{ group: ThreadGroupPart }>> | undefined;
  ReasoningGroup?: ComponentType<PropsWithChildren<{ group: ThreadGroupPart }>> | undefined;
  Sources?: ComponentType | undefined;
  Timing?: ComponentType | undefined;
  Composer?: ComponentType | undefined;
  isTranscript?: boolean | undefined;
  dockComposer?: boolean | undefined;
};

export type ThreadProps = {
  /** What the assistant is called on the welcome screen and on a transcript's answers. */
  assistantName?: string | undefined;
  components?: ThreadComponents | undefined;
  /** Where pages older than the loaded messages come from. Without one, none are asked for. */
  olderMessages?: OlderMessagesSource | undefined;
};

const EMPTY_COMPONENTS: ThreadComponents = {};

/**
 * A slot that draws nothing.
 *
 * Module scope rather than an inline `() => null`: the slots are read by component identity, so a
 * fresh function per render would remount the subtree around it.
 */
export const Hidden: FC = () => null;

const ThreadComponentsContext = createContext<ThreadComponents>(EMPTY_COMPONENTS);

// Startup exposes a loading placeholder thread; treat it as a new chat so
// the composer mounts centered. Loads after startup keep the docked layout.
const isNewChatView = (s: AssistantState) =>
  s.thread.messages.length === 0 && (!s.thread.isLoading || s.threads.isLoading);

// A switched thread that is still fetching its history: skeleton, not welcome.
const isHistoryLoadingView = (s: AssistantState) =>
  s.thread.messages.length === 0 &&
  s.thread.isLoading &&
  !s.thread.isDisabled &&
  !s.threads.isLoading;

const ThreadHistorySkeleton: FC = () => (
  <div
    data-slot="aui_thread-history-skeleton"
    role="status"
    className="animate-in fade-in fill-mode-both flex flex-col gap-y-6 [animation-delay:150ms] [animation-duration:200ms]"
  >
    <span className="sr-only">Loading conversation</span>
    <Skeleton className="ml-auto h-9 w-2/5 rounded-xl motion-reduce:animate-none" />
    <div className="flex flex-col gap-y-2">
      <Skeleton className="h-4 w-11/12 motion-reduce:animate-none" />
      <Skeleton className="h-4 w-4/5 motion-reduce:animate-none" />
      <Skeleton className="h-4 w-3/5 motion-reduce:animate-none" />
    </div>
    <Skeleton className="ml-auto h-9 w-1/3 rounded-xl motion-reduce:animate-none" />
    <div className="flex flex-col gap-y-2">
      <Skeleton className="h-4 w-10/12 motion-reduce:animate-none" />
      <Skeleton className="h-4 w-2/3 motion-reduce:animate-none" />
    </div>
  </div>
);

export const Thread: FC<ThreadProps> = ({
  assistantName = "Assistant",
  components = EMPTY_COMPONENTS,
  olderMessages,
}) => {
  const isEmpty = useAuiState(isNewChatView);
  const centered = isEmpty && !components.dockComposer;

  return (
    <ThreadComponentsContext.Provider value={components}>
      <AssistantNameContext.Provider value={assistantName}>
        <TranscriptModeContext.Provider value={components.isTranscript ?? false}>
          <CompactionNoteUI />
          <AgentCoreFileUI />
          <FileLinkScope>
            <ThreadRoot centered={centered} olderMessages={olderMessages} />
          </FileLinkScope>
        </TranscriptModeContext.Provider>
      </AssistantNameContext.Provider>
    </ThreadComponentsContext.Provider>
  );
};

const ThreadRoot: FC<{ centered: boolean; olderMessages: OlderMessagesSource | undefined }> = ({
  centered,
  olderMessages,
}) => {
  const { Welcome = ThreadWelcome, Composer: ComposerComponent = Composer } =
    useContext(ThreadComponentsContext);

  const [scrollElement, setScrollElement] = useState<HTMLDivElement | null>(null);
  const [setFooterElement, footerHeight] = useMeasuredHeight();
  const listRef = useRef<ThreadMessageListHandle>(null);
  const [atEnd, setAtEnd] = useState(true);

  return (
    <ThreadPrimitive.Root
      className="aui-root aui-thread-root bg-background @container flex h-full flex-col"
      style={{
        ["--thread-max-width" as string]: "44rem",
        ["--composer-bg" as string]: "var(--color-card)",
        ["--composer-radius" as string]: "1.5rem",
        ["--composer-padding" as string]: "8px",
      }}
    >
      <ThreadPrimitive.Viewport
        ref={setScrollElement}
        autoScroll={false}
        scrollToBottomOnRunStart={false}
        data-slot="aui_thread-viewport"
        className="relative flex flex-1 flex-col overflow-x-auto overflow-y-auto"
      >
        <div
          className={cn(
            "mx-auto flex w-full max-w-(--thread-max-width) flex-1 flex-col px-4 pt-4",
            centered && "justify-center",
          )}
        >
          <AuiIf condition={isNewChatView}>
            <Welcome />
          </AuiIf>
          <AuiIf condition={isHistoryLoadingView}>
            <ThreadHistorySkeleton />
          </AuiIf>

          <ThreadMessageList
            ref={listRef}
            scrollElement={scrollElement}
            paddingEnd={footerHeight}
            Message={ThreadMessage}
            onAtEndChange={setAtEnd}
            olderMessages={olderMessages}
          />

          <div className={cn("flex flex-col", !centered && "sticky bottom-0 mt-auto h-0")}>
            <ThreadPrimitive.ViewportFooter
              ref={setFooterElement}
              className={cn(
                "aui-thread-viewport-footer bg-background flex flex-col gap-4 overflow-visible pb-4 md:pb-6",
                !centered && "absolute inset-x-0 bottom-0 rounded-t-(--composer-radius)",
              )}
            >
              <ThreadScrollToBottom
                atEnd={atEnd}
                onScrollToEnd={() => listRef.current?.scrollToEnd({ behavior: "smooth" })}
              />
              <ComposerDraft />
              <ThreadFollowupSuggestions />
              <ComposerComponent />
              <AuiIf condition={(s) => isNewChatView(s)}>
                <ThreadSuggestions />
              </AuiIf>
            </ThreadPrimitive.ViewportFooter>
          </div>
        </div>
      </ThreadPrimitive.Viewport>
    </ThreadPrimitive.Root>
  );
};

/** The local calendar day, as a value two dates on the same day always share. */
const dayKey = (date: Date) => `${date.getFullYear()}-${date.getMonth()}-${date.getDate()}`;

/** "Today" and "Yesterday" beat a date nobody has to decode; older days get the date. */
function dayLabel(date: Date): string {
  const today = new Date();
  const yesterday = new Date(today);
  yesterday.setDate(today.getDate() - 1);

  if (dayKey(date) === dayKey(today)) return "Today";
  if (dayKey(date) === dayKey(yesterday)) return "Yesterday";

  return date.toLocaleDateString(undefined, {
    month: "short",
    day: "numeric",
    // A year is noise until the conversation actually spans one.
    ...(date.getFullYear() === today.getFullYear() ? {} : { year: "numeric" }),
  });
}

/**
 * The label for a rule above this message, or `null` when it continues the day above it.
 *
 * The selector returns a string rather than the message it derived it from, so a re-render with an
 * unchanged day is not a state change and does not repaint the thread.
 */
const useDayBreak = () =>
  useAuiState((s) => {
    // `s.message.index` rather than a search through `s.thread.messages`: this selector re-runs on
    // every store update, and streaming updates the store per chunk, so a scan here would cost the
    // whole thread on every frame of every answer.
    const previous = s.thread.messages[s.message.index - 1];
    const day = dayKey(s.message.createdAt);

    // A message read back from AgentCore's history carries no time, so there is no day to rule off.
    if (isUntimed(s.message) || (previous && isUntimed(previous))) return null;

    if (previous && dayKey(previous.createdAt) === day) return null;

    return dayLabel(s.message.createdAt);
  });

const ThreadMessage: FC = () => {
  const { AssistantMessage: AssistantMessageComponent = AssistantMessage } =
    useContext(ThreadComponentsContext);
  const role = useAuiState((s) => s.message.role);
  const isEditing = useAuiState((s) => s.message.composer.isEditing);
  const dayBreak = useDayBreak();

  const message = isEditing ? (
    <EditComposer />
  ) : role === "user" ? (
    <UserMessage />
  ) : (
    <AssistantMessageComponent />
  );

  if (!dayBreak) return message;

  return (
    <>
      <DayDivider day={dayBreak} className="mx-2 my-3" />
      {message}
    </>
  );
};

const ThreadScrollToBottom: FC<{ atEnd: boolean; onScrollToEnd: () => void }> = ({
  atEnd,
  onScrollToEnd,
}) => {
  return (
    <TooltipIconButton
      tooltip="Scroll to bottom"
      variant="outline"
      disabled={atEnd}
      onClick={onScrollToEnd}
      className="aui-thread-scroll-to-bottom dark:border-border dark:bg-background dark:hover:bg-accent absolute -top-12 z-10 self-center rounded-full p-4 disabled:invisible"
    >
      <ArrowDownIcon />
    </TooltipIconButton>
  );
};

const ThreadWelcome: FC = () => {
  const assistantName = useContext(AssistantNameContext);

  return (
    <div className="aui-thread-welcome-root mb-6 flex flex-col items-center px-4 text-center">
      <h1 className="aui-thread-welcome-message-inner fade-in slide-in-from-bottom-1 animate-in fill-mode-both text-2xl font-medium tracking-tight duration-200">
        {assistantName}
      </h1>
    </div>
  );
};

const ThreadSuggestions: FC = () => {
  return (
    <div className="aui-thread-welcome-suggestions flex w-full flex-wrap items-center justify-center gap-2 px-4 empty:hidden">
      <ThreadPrimitive.Suggestions>{() => <ThreadSuggestionItem />}</ThreadPrimitive.Suggestions>
    </div>
  );
};

const ThreadSuggestionItem: FC = () => {
  return (
    <div className="aui-thread-welcome-suggestion-display fade-in slide-in-from-bottom-2 animate-in fill-mode-both duration-200">
      <SuggestionPrimitive.Trigger send asChild>
        <Button
          variant="ghost"
          className="aui-thread-welcome-suggestion text-foreground hover:bg-muted border-border/60 h-auto gap-1.5 rounded-full border px-3.5 py-1.5 text-sm font-normal whitespace-nowrap transition-colors"
        >
          <SuggestionPrimitive.Title className="aui-thread-welcome-suggestion-text-1" />
          <SuggestionPrimitive.Description className="aui-thread-welcome-suggestion-text-2 empty:hidden" />
        </Button>
      </SuggestionPrimitive.Trigger>
    </div>
  );
};

/**
 * Sends the composer's words past an approval that is still waiting.
 *
 * `@assistant-ui/react-ag-ui` refuses a new run while an AG-UI interrupt is open, and the refusal
 * surfaces nowhere: the words would clear and nothing would happen. So while one is open, a send
 * steers away instead: the open approvals go up as dismissed with the words beside them, and
 * AgentCore runs the words as a new turn that has moved on.
 *
 * @returns `null` when no approval waits, so the composer sends as usual.
 */
function useSteerAwaySend(): (() => void) | null {
  const aui = useAui();
  const waiting = useAgUiInterrupts().length > 0;
  const steerAway = useAgUiSteerAway();

  if (!waiting) return null;

  return () => {
    const text = aui.composer().getState().text.trim();
    if (text.length === 0) return;
    aui.composer().setText("");
    void steerAway(text);
  };
}

const SteerAwayContext = createContext<(() => void) | null>(null);

const Composer: FC = () => {
  const steerAwaySend = useSteerAwaySend();

  return (
    <SteerAwayContext.Provider value={steerAwaySend}>
      <ComposerPrimitive.Root className="aui-composer-root relative flex w-full flex-col">
        <ComposerPrimitive.AttachmentDropzone asChild>
          <div
            data-slot="aui_composer-shell"
            className="border-border/60 data-[dragging=true]:border-ring focus-within:border-border dark:border-muted-foreground/15 dark:focus-within:border-muted-foreground/30 flex w-full cursor-text flex-col gap-2 rounded-(--composer-radius) border bg-(--composer-bg) p-(--composer-padding) transition-[border-color] data-[dragging=true]:border-dashed data-[dragging=true]:bg-[color-mix(in_oklab,var(--color-accent)_50%,var(--color-background))]"
          >
            <ComposerAttachments />
            <ComposerPrimitive.Input
              placeholder="Send a message..."
              className="aui-composer-input caret-primary placeholder:text-muted-foreground/60 max-h-48 min-h-10 w-full resize-none bg-transparent px-2.5 py-1 text-base leading-6 outline-none"
              rows={1}
              autoFocus
              enterKeyHint="send"
              aria-label="Message input"
              {...(steerAwaySend
                ? {
                    submitMode: "none" as const,
                    onKeyDown: (event: React.KeyboardEvent) => {
                      if (event.key !== "Enter" || event.shiftKey || event.nativeEvent.isComposing)
                        return;
                      event.preventDefault();
                      steerAwaySend();
                    },
                  }
                : {})}
            />
            <ComposerAction />
          </div>
        </ComposerPrimitive.AttachmentDropzone>
      </ComposerPrimitive.Root>
    </SteerAwayContext.Provider>
  );
};

/**
 * The row under the input: attachments on the left, voice and send on the right. The handoff
 * reply box renders this too, with attachments hidden — one send button everywhere, so the two
 * composers cannot drift into a square button here and a round one there again.
 */
export const ComposerAction: FC<{ showAttachments?: boolean }> = ({ showAttachments = true }) => {
  const steerAwaySend = useContext(SteerAwayContext);

  return (
    <div className="aui-composer-action-wrapper relative flex items-center justify-between">
      {showAttachments ? <ComposerAddAttachment /> : <span />}
      <div className="flex items-center gap-1.5">
        <AuiIf condition={(s) => s.thread.capabilities.dictation}>
          <AuiIf condition={(s) => s.composer.dictation == null}>
            <ComposerPrimitive.Dictate asChild>
              <TooltipIconButton
                tooltip="Voice input"
                side="bottom"
                type="button"
                variant="ghost"
                size="icon"
                className="aui-composer-dictate text-muted-foreground hover:text-foreground size-7 rounded-full"
                aria-label="Start voice input"
              >
                <MicIcon className="aui-composer-dictate-icon size-4" />
              </TooltipIconButton>
            </ComposerPrimitive.Dictate>
          </AuiIf>
          <AuiIf condition={(s) => s.composer.dictation != null}>
            <ComposerPrimitive.StopDictation asChild>
              <TooltipIconButton
                tooltip="Stop dictation"
                side="bottom"
                type="button"
                variant="ghost"
                size="icon"
                className="aui-composer-stop-dictation text-destructive size-7 rounded-full"
                aria-label="Stop voice input"
              >
                <SquareIcon className="aui-composer-stop-dictation-icon size-3.5 animate-pulse fill-current" />
              </TooltipIconButton>
            </ComposerPrimitive.StopDictation>
          </AuiIf>
        </AuiIf>
        <AuiIf condition={(s) => !s.thread.isRunning}>
          {steerAwaySend ? (
            <TooltipIconButton
              tooltip="Send message"
              side="bottom"
              type="button"
              variant="default"
              size="icon"
              className="aui-composer-send size-7 rounded-full"
              aria-label="Send message"
              onClick={steerAwaySend}
            >
              <ArrowUpIcon className="aui-composer-send-icon size-4" />
            </TooltipIconButton>
          ) : (
            <ComposerPrimitive.Send asChild>
              <TooltipIconButton
                tooltip="Send message"
                side="bottom"
                type="button"
                variant="default"
                size="icon"
                className="aui-composer-send size-7 rounded-full"
                aria-label="Send message"
              >
                <ArrowUpIcon className="aui-composer-send-icon size-4" />
              </TooltipIconButton>
            </ComposerPrimitive.Send>
          )}
        </AuiIf>
        <AuiIf condition={(s) => s.thread.isRunning}>
          <ComposerPrimitive.Cancel asChild>
            <Button
              type="button"
              variant="default"
              size="icon"
              className="aui-composer-cancel size-7 rounded-full"
              aria-label="Stop generating"
            >
              <SquareIcon className="aui-composer-cancel-icon size-3.5 fill-current" />
            </Button>
          </ComposerPrimitive.Cancel>
        </AuiIf>
      </div>
    </div>
  );
};

/** How this message ended, or `undefined` while it is still running or is the caller's own. */
const useAssistantStatus = () =>
  useAuiState((s) => (s.message.role === "assistant" ? s.message.status : undefined));

/** The error a run carries is `unknown`, and only a string of it can go on screen. */
function errorDetail(error: unknown): string {
  if (error === undefined || error === null) return "The run did not finish.";
  if (typeof error === "string") return error;
  if (error instanceof Error) return error.message;

  try {
    return JSON.stringify(error);
  } catch {
    return String(error);
  }
}

const MessageError: FC = () => {
  const status = useAssistantStatus();
  const { disabled, reload } = useActionBarReload();
  const [retrying, setRetrying] = useState(false);

  if (status?.type !== "incomplete" || status.reason !== "error") return null;

  return (
    <ErrorState
      className="mt-2 max-w-none"
      title="Something went wrong"
      detail={errorDetail(status.error)}
      // `reload` is null while the thread is busy. Showing the spinner then would be a lie: the
      // click did nothing, and the row would sit spinning forever.
      retrying={retrying}
      onRetry={() => {
        if (disabled) return;
        setRetrying(true);
        reload();
      }}
    />
  );
};

/**
 * The marker under an answer the caller stopped.
 *
 * Without it a cancelled turn just ends mid-sentence and reads as a crash. `words` is empty on
 * purpose — the partial answer is already drawn above by the message parts, and passing it again
 * would print it twice. What is left of that paragraph is the caret, which marks the cut.
 */
const StoppedRunNotice: FC = () => {
  const status = useAssistantStatus();
  const { disabled, reload } = useActionBarReload();
  const [discarded, setDiscarded] = useState(false);

  if (discarded) return null;
  if (status?.type !== "incomplete" || status.reason !== "cancelled") return null;

  return (
    <StoppedRun
      className="mt-2 max-w-none"
      words={[]}
      reason="stopped"
      onContinue={() => {
        if (!disabled) reload();
      }}
      onDiscard={() => setDiscarded(true)}
    />
  );
};

/**
 * How long the turn took, under the answer.
 *
 * Reads `message.metadata.timing`, which `@assistant-ui/react-ag-ui` fills in as a run streams.
 */
const MessageTimingFooter: FC = () => {
  const timing = useMessageTiming();
  const status = useAssistantStatus();
  if (timing?.totalStreamTime === undefined) return null;
  // A run with no first token yet has nothing to time; "took 0.0s" would only be a placeholder.
  if (timing.firstTokenTime === undefined && status?.type === "running") return null;

  const seconds = (ms: number) => `${(ms / 1000).toFixed(1)}s`;

  return (
    <MessageTimingStats
      className="mt-1.5 max-w-none"
      stats={[
        { label: "took", value: seconds(timing.totalStreamTime) },
        ...(timing.firstTokenTime !== undefined
          ? [{ label: "first token", value: seconds(timing.firstTokenTime) }]
          : []),
        ...(timing.tokensPerSecond !== undefined
          ? [{ label: "tok/s", value: timing.tokensPerSecond.toFixed(1) }]
          : []),
      ]}
    />
  );
};

/**
 * One provider-metadata bag, read defensively: the shape is ours by convention, not by type.
 */
function metadataString(bag: PartProviderMetadata[string] | undefined, key: string): string {
  const value = bag?.[key];
  return typeof value === "string" ? value : "";
}

/**
 * Turns one cited part into the card `Sources` draws. A `url` source gets its hostname, the
 * closest thing a card grid built for web citations has to a "domain". A `document` source has no
 * URL at all — a knowledge card's locator (`p.27`) says more than its media type ever could, so
 * that leads, and the producer name (`knowledge`) is the fallback when a card has no locator.
 */
function sourceCardOf(part: Extract<PartState, { type: "source" }>): Source {
  if (part.sourceType === "url") {
    // `title` is optional on the `url` variant of the wire type even though this app's own
    // producer always sets it (see `foldSource`'s `title ?? id` fallback) — fall back the same
    // way here so the type matches what is already true at runtime.
    return { id: part.id, domain: new URL(part.url).hostname, title: part.title ?? part.id };
  }

  const agentcore = part.providerMetadata?.agentcore;
  const locator = metadataString(agentcore, "locator");
  const origin = metadataString(agentcore, "origin");

  return { id: part.id, domain: locator || origin, title: part.title };
}

/** Turns one source AgentCore cited over AG-UI into the card `Sources` draws. */
function agentCoreSourceCardOf(source: AgentCoreSource): Source {
  if (source.source_type === "url" && source.url) {
    return {
      id: source.id,
      domain: new URL(source.url).hostname,
      title: source.title || source.id,
    };
  }

  return { id: source.id, domain: source.locator || source.origin || "", title: source.title };
}

/**
 * `Sources` is a collection component — one "Sources N" toggle over a card grid — not a chip
 * meant to repeat per citation. So this reads the whole message's parts once and draws one grid,
 * instead of the switch below drawing one grid per part.
 *
 * Selects the parts array itself, not a filtered copy: `useAuiState` runs the selector inside
 * `getSnapshot`, and a selector that allocates a new array every call never sees its result count
 * as equal to the last, so it would re-render forever. Filtering happens after the selector
 * returns, on a plain array.
 */
const MessageSources: FC = () => {
  const parts = useAuiState((s) => s.message.parts);
  const [open, setOpen] = useState(false);

  const sources = parts.flatMap((part): Source[] => {
    if (part.type === "source") return [sourceCardOf(part)];
    if (part.type === "data" && part.name === SourcePart) {
      return [agentCoreSourceCardOf(part.data as AgentCoreSource)];
    }
    return [];
  });

  if (sources.length === 0) return null;

  return <Sources sources={sources} open={open} onOpenChange={setOpen} />;
};

/**
 * The host's own line — "Dana joined", "Dana left". An assistant row with a system speaker, drawn
 * as a centered event rather than an answer: no bubble, no copy/retry/more bar, since none of
 * those act on something nobody wrote.
 */
const SystemNote: FC = () => {
  return (
    <div data-slot="aui_system-note" className="flex justify-center px-2">
      <div className="text-muted-foreground text-center text-[13px] leading-relaxed">
        <MessagePrimitive.Parts components={{ Text: MarkdownText }} />
      </div>
    </div>
  );
};

/**
 * A staff reply in a transcript: the support side's bubble, on the right where the viewer's own
 * words belong. The model's answers keep the full-width layout; staff get a bubble in the
 * primary colour, so the two sides read apart even before the name above them. The action bar is
 * the shared one — retry already limits itself to the model's answers.
 */
const StaffMessage: FC = () => {
  return (
    <MessagePrimitive.Root
      data-slot="aui_staff-message-root"
      className="fade-in slide-in-from-bottom-1 animate-in grid auto-rows-auto grid-cols-[minmax(72px,1fr)_auto] content-start gap-y-2 px-2 duration-150 [&:where(>*)]:col-start-2"
      data-role="assistant"
    >
      <div className="aui-staff-message-content-wrapper relative col-start-2 min-w-0">
        <div className="mb-1 flex justify-end">
          <MessageSpeaker />
        </div>
        <div className="aui-staff-message-content bg-primary text-primary-foreground rounded-xl px-4 py-2 wrap-break-word empty:hidden ml-auto w-fit max-w-full">
          <MessagePrimitive.Parts components={{ Text: MarkdownText }} />
        </div>
      </div>

      <div
        data-slot="aui_staff-message-footer"
        className="col-span-full flex items-center justify-end"
      >
        <AssistantActionBar />
      </div>
    </MessagePrimitive.Root>
  );
};

/**
 * Whether another assistant message follows this one in the same turn.
 *
 * AgentCore's AG-UI endpoint sends a turn as one message per block of words (`turn-{k}.{n}`): words
 * that start again after a tool call open the next one. They read as one answer, so only the last
 * of them carries the answer's timing and action bar. A staff reply or a host note is never a block.
 */
const useContinuesTurn = () =>
  useAuiState((s) => {
    const next = s.thread.messages[s.message.index + 1];
    const turn = turnOf(s.message.id);
    return next?.role === "assistant" && turn !== null && turnOf(next.id) === turn;
  });

/** The `turn-{k}` an AG-UI block id belongs to, or `null` for any other message. */
const turnOf = (id: string) => /^(turn-\d+)\.\d+$/.exec(id)?.[1] ?? null;

const AssistantMessage: FC = () => {
  const {
    OpenUI: OpenUIComponent = OpenUIAssistantMessage,
    ToolFallback: ToolFallbackComponent = ToolFallback,
    ToolGroup,
    ReasoningGroup,
    Sources: SourcesSection = MessageSources,
    Timing: TimingSection = MessageTimingFooter,
  } = useContext(ThreadComponentsContext);

  const ACTION_BAR_PT = "pt-1.5";

  const ACTION_BAR_HEIGHT = `min-h-8.5 ${ACTION_BAR_PT}`;

  // The host's own lines ("Dana joined") are assistant rows with a system speaker. They read as
  // events, not answers: centered, with no action bar.
  const speaker = useSpeaker();

  const isTranscript = useContext(TranscriptModeContext);

  const continues = useContinuesTurn();

  if (speaker?.kind === "system") return <SystemNote />;

  // A staff reply is the support side talking, so in a transcript it gets that side's bubble
  // rather than the model's full-width answer layout.
  if (isTranscript && speaker?.kind === "human") return <StaffMessage />;

  return (
    <MessagePrimitive.Root
      data-slot="aui_assistant-message-root"
      data-role="assistant"
      className="fade-in slide-in-from-bottom-1 animate-in relative duration-150"
    >
      <div
        data-slot="aui_assistant-message-content"
        className="text-foreground px-2 leading-relaxed wrap-break-word"
      >
        <MessageSpeaker />
        <MessagePrimitive.GroupedParts
          groupBy={groupPartByType({
            reasoning: ["group-chainOfThought", "group-reasoning"],
            "tool-call": ["group-chainOfThought", "group-tool"],
            "standalone-tool-call": [],
          })}
        >
          {({ part, children }) => {
            switch (part.type) {
              case "group-chainOfThought":
                return <div data-slot="aui_chain-of-thought">{children}</div>;
              case "group-tool":
                if (ToolGroup) {
                  return <ToolGroup group={part}>{children}</ToolGroup>;
                }
                return (
                  <ToolGroupRoot variant="ghost">
                    <ToolGroupTrigger
                      count={part.indices.length}
                      active={part.status.type === "running"}
                    />
                    <ToolGroupContent>{children}</ToolGroupContent>
                  </ToolGroupRoot>
                );
              case "group-reasoning": {
                if (ReasoningGroup) {
                  return <ReasoningGroup group={part}>{children}</ReasoningGroup>;
                }
                const running = part.status.type === "running";
                return (
                  <ReasoningRoot streaming={running}>
                    <ReasoningTrigger active={running} />
                    <ReasoningContent aria-busy={running}>
                      <ReasoningText>{children}</ReasoningText>
                    </ReasoningContent>
                  </ReasoningRoot>
                );
              }
              case "text":
                return <OpenUIComponent />;
              case "reasoning":
                return <Reasoning {...part} />;
              case "tool-call":
                return part.toolUI ?? <ToolFallbackComponent {...part} />;
              case "data":
                return part.dataRendererUI;
              case "file":
                // A kept picture is drawn by the words that link it, live and on reload alike.
                if (isPicture(part.mimeType)) return null;
                return (
                  <div data-slot="aui_assistant-message-file" className="py-1">
                    <File {...part} />
                  </div>
                );
              case "image":
                // OpenUI already draws the assistant's pictures.
                return null;
              case "source":
                // Drawn collectively in `MessageSources`.
                return null;
              case "indicator":
                return (
                  <TypingIndicator
                    data-slot="aui_assistant-message-indicator"
                    variant="bare"
                    className="py-2"
                  />
                );
              default:
                return null;
            }
          }}
        </MessagePrimitive.GroupedParts>
        <SourcesSection />
        <StoppedRunNotice />
        <MessageError />
        {continues ? null : <TimingSection />}
      </div>

      {continues ? null : (
        <div
          data-slot="aui_assistant-message-footer"
          className={cn("ms-2 flex items-center", ACTION_BAR_HEIGHT)}
        >
          <AssistantActionBar />
        </div>
      )}
    </MessagePrimitive.Root>
  );
};

const AssistantActionBar: FC = () => {
  // Retry replays the turn's request. A staff reply is history, not a request, so only the
  // model's own answers offer it; copy and export stay for every real message.
  const speaker = useSpeaker();
  const canRetry = !speaker || speaker.kind === "agent";

  return (
    <ActionBarPrimitive.Root
      hideWhenRunning
      autohide="not-last"
      className="aui-assistant-action-bar-root text-muted-foreground animate-in fade-in col-start-3 row-start-2 -ms-1 flex gap-1 duration-200"
    >
      <ActionBarPrimitive.Copy asChild>
        <TooltipIconButton tooltip="Copy">
          <AuiIf condition={(s) => s.message.isCopied}>
            <CheckIcon className="animate-in zoom-in-50 fade-in duration-200 ease-out" />
          </AuiIf>
          <AuiIf condition={(s) => !s.message.isCopied}>
            <CopyIcon className="animate-in zoom-in-75 fade-in duration-150" />
          </AuiIf>
        </TooltipIconButton>
      </ActionBarPrimitive.Copy>
      {canRetry ? <Regenerate /> : null}
      <ActionBarMorePrimitive.Root>
        <ActionBarMorePrimitive.Trigger asChild>
          <TooltipIconButton tooltip="More" className="data-[state=open]:bg-accent">
            <MoreHorizontalIcon />
          </TooltipIconButton>
        </ActionBarMorePrimitive.Trigger>
        <ActionBarMorePrimitive.Content
          side="bottom"
          align="start"
          sideOffset={6}
          className="aui-action-bar-more-content bg-popover text-popover-foreground data-[state=open]:fade-in-0 data-[state=open]:zoom-in-95 data-[state=open]:animate-in data-[state=closed]:fade-out-0 data-[state=closed]:zoom-out-95 data-[state=closed]:animate-out data-[side=bottom]:slide-in-from-top-2 data-[side=left]:slide-in-from-right-2 data-[side=right]:slide-in-from-left-2 data-[side=top]:slide-in-from-bottom-2 z-50 min-w-[8rem] overflow-hidden rounded-xl border p-1.5"
        >
          <ActionBarPrimitive.ExportMarkdown asChild>
            <ActionBarMorePrimitive.Item className="aui-action-bar-more-item hover:bg-accent hover:text-accent-foreground focus:bg-accent focus:text-accent-foreground flex cursor-pointer items-center gap-2 rounded-lg px-2.5 py-1.5 text-sm outline-none select-none">
              <DownloadIcon className="size-4" />
              Export as Markdown
            </ActionBarMorePrimitive.Item>
          </ActionBarPrimitive.ExportMarkdown>
        </ActionBarMorePrimitive.Content>
      </ActionBarMorePrimitive.Root>
    </ActionBarPrimitive.Root>
  );
};

const UserFilePart: FileMessagePartComponent = (part) => (
  <div data-slot="aui_user-message-file" className="py-1">
    <File {...part} />
  </div>
);

const UserImagePart: ImageMessagePartComponent = (part) => (
  <div data-slot="aui_user-message-image" className="py-1">
    <Image {...part} />
  </div>
);

/**
 * The visitor's bubble in a transcript. The live chat shows no author — there is only one person
 * who could have written it — but a handoff has three, so the bubble is signed "Visitor" and the
 * edit affordance is gone: history is read, not rewritten.
 */
const UserMessage: FC = () => {
  const isTranscript = useContext(TranscriptModeContext);

  return (
    <MessagePrimitive.Root
      data-slot="aui_user-message-root"
      className={cn(
        "fade-in slide-in-from-bottom-1 animate-in grid auto-rows-auto content-start gap-y-2 px-2 duration-150",
        // The live chat's caller reads their own words: right. A transcript's viewer is staff,
        // so the visitor is the other side: left, with staff bubbles answering from the right.
        isTranscript
          ? "grid-cols-[auto_minmax(72px,1fr)] [&:where(>*)]:col-start-1"
          : "grid-cols-[minmax(72px,1fr)_auto] [&:where(>*)]:col-start-2",
      )}
      data-role="user"
    >
      <UserMessageAttachments />

      <div
        className={cn(
          "aui-user-message-content-wrapper relative min-w-0",
          isTranscript ? "col-start-1" : "col-start-2",
        )}
      >
        {isTranscript ? (
          <div
            data-slot="aui_user-message-author"
            className="text-muted-foreground mb-1 flex items-center justify-start gap-1.5 text-xs"
          >
            <span className="font-medium">Visitor</span>
          </div>
        ) : null}
        <div
          className={cn(
            "aui-user-message-content peer rounded-xl px-4 py-2 wrap-break-word empty:hidden",
            isTranscript ? "bg-muted text-foreground" : "bg-primary text-primary-foreground",
          )}
        >
          <MessagePrimitive.Parts components={{ File: UserFilePart, Image: UserImagePart }} />
        </div>
        {isTranscript ? null : (
          <AuiIf condition={(s) => s.thread.capabilities.edit}>
            <div className="aui-user-action-bar-wrapper absolute start-0 top-1/2 -translate-x-full -translate-y-1/2 pe-2 peer-empty:hidden rtl:translate-x-full">
              <UserActionBar />
            </div>
          </AuiIf>
        )}
      </div>
    </MessagePrimitive.Root>
  );
};

const UserActionBar: FC = () => {
  return (
    <ActionBarPrimitive.Root
      hideWhenRunning
      autohide="not-last"
      className="aui-user-action-bar-root flex flex-col items-end"
    >
      <ActionBarPrimitive.Edit asChild>
        <TooltipIconButton tooltip="Edit" className="aui-user-action-edit">
          <PencilIcon />
        </TooltipIconButton>
      </ActionBarPrimitive.Edit>
    </ActionBarPrimitive.Root>
  );
};

const EditComposer: FC = () => {
  return (
    <MessagePrimitive.Root data-slot="aui_edit-composer-wrapper" className="flex flex-col px-2">
      <ComposerPrimitive.Root className="aui-edit-composer-root border-border/60 dark:border-muted-foreground/15 ms-auto flex w-full max-w-[85%] cursor-text flex-col rounded-(--composer-radius) border bg-(--composer-bg)">
        <ComposerPrimitive.Input
          className="aui-edit-composer-input text-foreground min-h-14 w-full resize-none bg-transparent px-4 pt-3 pb-1 text-base outline-none"
          autoFocus
        />
        <div className="aui-edit-composer-footer mx-2.5 mb-2.5 flex items-center gap-1.5 self-end">
          <ComposerPrimitive.Cancel asChild>
            <Button variant="ghost" size="sm" className="h-8 rounded-full px-3.5">
              Cancel
            </Button>
          </ComposerPrimitive.Cancel>
          <ComposerPrimitive.Send asChild>
            <Button size="sm" className="h-8 rounded-full px-3.5">
              Update
            </Button>
          </ComposerPrimitive.Send>
        </div>
      </ComposerPrimitive.Root>
    </MessagePrimitive.Root>
  );
};
