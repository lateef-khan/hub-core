/** What a Person said was wrong with a bad answer. */
export type FeedbackDetails = { reasons: string[]; note: string };

/**
 * Packs the picks and the note into the one `comment` string assistant-ui's feedback carries.
 *
 * @returns The comment, or `undefined` when there is nothing to say.
 */
export function encodeDetails({ reasons, note }: FeedbackDetails): string | undefined {
  return reasons.length > 0 || note.trim() ? JSON.stringify({ reasons, note }) : undefined;
}

/**
 * Reads a `comment` back. A comment this module did not write is taken as the note alone.
 *
 * @param comment What assistant-ui's feedback carried, or `undefined` for none.
 */
export function decodeDetails(comment: string | undefined): FeedbackDetails {
  if (!comment) return { reasons: [], note: "" };

  try {
    const read: unknown = JSON.parse(comment);
    if (typeof read === "object" && read !== null && "reasons" in read && "note" in read) {
      const { reasons, note } = read as { reasons: unknown; note: unknown };
      if (
        Array.isArray(reasons) &&
        reasons.every((r) => typeof r === "string") &&
        typeof note === "string"
      ) {
        return { reasons, note };
      }
    }
  } catch {
    // Not ours: fall through to a plain note.
  }

  return { reasons: [], note: comment };
}
