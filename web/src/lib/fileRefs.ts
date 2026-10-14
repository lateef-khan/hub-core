/**
 * How the browser points at a file of the current thread without holding a link to it.
 *
 * A storage link is minted when a person clicks, or when a picture is drawn, and lives a few minutes.
 * Everything stored or rendered ahead of that holds this reference instead: a same-page fragment,
 * which markdown sanitisers let through, which a click can be told apart by, and which goes
 * nowhere if nothing handles it.
 */

const Prefix = "#file/";

/** The reference to one file of the thread, by the name the model gave it. */
export function fileHref(name: string): string {
  // `encodeURIComponent` leaves these, and an unbalanced `)` would end a markdown link early.
  const escaped = encodeURIComponent(name).replace(
    /[!'()*]/g,
    (char) => `%${char.charCodeAt(0).toString(16).toUpperCase()}`,
  );
  return `${Prefix}${escaped}`;
}

/**
 * The file name in an AgentCore file door, `…/agui/threads/{threadId}/files/{name}`, still
 * percent-encoded. AgentCore hands every stored file (an upload, or a file the agent published)
 * to the browser as its door, which needs the caller's sign-in, so it is drawn and opened the same
 * way as a `#file/` reference: through a link minted for it.
 */
function doorName(href: string): string | null {
  if (!/^https?:\/\//i.test(href)) return null;

  try {
    return /\/agui\/threads\/[^/]+\/files\/([^/]+)$/.exec(new URL(href).pathname)?.[1] ?? null;
  } catch {
    return null;
  }
}

/** Whether the href is shaped like a file reference, whether or not it names a usable file. */
export function isFileHref(href: string): boolean {
  return href.startsWith(Prefix) || doorName(href) !== null;
}

/**
 * Reads a percent-encoded file name once, as the model wrote it.
 *
 * @returns The name, or `null` when it holds a bad escape.
 */
export function decodeFileName(encoded: string): string | null {
  try {
    return decodeURIComponent(encoded);
  } catch {
    return null;
  }
}

/**
 * The file name a reference or a file door points at, or `null` when the href is anything else,
 * names nothing, or names something that is not a plain file (empty, `.`, `..`, a path).
 */
export function fileNameOf(href: string | null | undefined): string | null {
  if (!href) return null;

  const encoded = href.startsWith(Prefix) ? href.slice(Prefix.length) : doorName(href);
  if (encoded === null) return null;

  const name = decodeFileName(encoded);
  if (name === null || name === "" || name === "." || name === "..") return null;

  return /[/\\]/.test(name) ? null : name;
}
