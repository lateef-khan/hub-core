import { decodeFileName, fileHref } from "@/lib/fileRefs";
import { isOpenUiProgram } from "@/lib/openUiProgram";

/**
 * The model links a file it wrote as `sandbox:/<path>/<name>`. The host asks every model for that
 * form, whatever vendor runs it, and leaves it in the words on purpose: the model reads its own
 * replies back next turn, and a route or a signed link in there would be a thing for it to learn.
 * So the browser is where the link becomes something a click can open.
 *
 * The name is the last path segment, percent-decoded once. The host's own form has no directory,
 * but a model may still write the path it really used, such as OpenAI's `/mnt/data`.
 */

/** The names of the files the host kept, which are the only ones a link can point at. */
export type KeptFiles = ReadonlySet<string>;

/** `sandbox:` then any directories, capturing the file name after the last slash. */
const SandboxPath = String.raw`sandbox:(?:\/[^\s)"'<>/]+)*\/([^\s)"'<>/]+)`;

const SandboxLink = new RegExp(SandboxPath, "g");

// CommonMark also allows the destination in angle brackets: `[label](<sandbox:/name>)`.
const WrappedSandboxLink = new RegExp(String.raw`(!?)\[([^\]]*)\]\(<?${SandboxPath}>?\)`, "g");

/**
 * Points every sandbox link in the text at the file's reference (see `fileRefs`).
 *
 * A file the host kept gets its reference. A file the host did not keep (refused by the policy, or
 * lost) has nowhere to point, so the markdown link is unwrapped to its label: `[chart](sandbox:…)`
 * becomes `chart`, and a bare `sandbox:…` becomes the file's name. Nothing is left that a click
 * could follow to a dead end.
 *
 * @param text The reply's words, markdown included.
 * @param kept The files the host kept.
 * @returns The same words, with no `sandbox:` link left in them.
 */
export function resolveSandboxLinks(text: string, kept: KeptFiles): string {
  if (!text.includes("sandbox:/")) {
    return text;
  }

  // A bare reference stays bare only where a program holds a quoted value, such as an action's url.
  // In prose it is a link, since a bare fragment would read as text nobody can click.
  const program = isOpenUiProgram(text);
  const nameOf = (encoded: string) => decodeFileName(encoded) ?? encoded;
  // A name written into the words must not break the program's string literal around it.
  const literal = (words: string) => (program ? words.replace(/[\\"]/g, "\\$&") : words);
  const labelOf = (name: string) => literal(name.replace(/[[\]\\]/g, "\\$&"));

  // Wrapped links first, so an unkept file loses its brackets and not only its target, and a kept
  // one is not wrapped a second time by the bare pass.
  const unwrapped = text.replace(
    WrappedSandboxLink,
    (_whole, bang: string, label: string, encoded: string) => {
      const name = nameOf(encoded);
      // OpenUI draws a markdown picture in a card with its own renderer, which cannot ask for a
      // link when the picture is drawn. In a program the picture is offered as a link instead.
      const lead = program ? "" : bang;
      return kept.has(name)
        ? `${lead}[${label || labelOf(name)}](${fileHref(name)})`
        : label || literal(name);
    },
  );

  return unwrapped.replace(SandboxLink, (_whole, encoded: string, at: number) => {
    const name = nameOf(encoded);
    if (!kept.has(name)) return literal(name);

    const quoted = /["']/.test(unwrapped[at - 1] ?? "");
    return program && quoted ? fileHref(name) : `[${labelOf(name)}](${fileHref(name)})`;
  });
}
