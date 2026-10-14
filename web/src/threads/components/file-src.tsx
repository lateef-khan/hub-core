import type { FC, ReactNode } from "react";

import { fileNameOf, isFileHref } from "@/shared/utils/file-refs.util";

import { useThreadFileUrls } from "../hooks/use-thread-file-urls";

/**
 * Resolves a picture source that may be a file reference, for a renderer that draws it itself.
 *
 * A source that is not a file reference is returned as it is. A reference gets its link when this
 * is mounted, which is when the picture is first drawn, so a picture inside a tab or a dialog asks
 * only when it is opened.
 *
 * @param srcs The sources, in any mix.
 * @returns One entry per source: what to draw, `undefined` while a link is being asked for, or
 * `null` when the host refused.
 */
export function useFileSources(srcs: readonly string[]): readonly (string | null | undefined)[] {
  const urls = useThreadFileUrls(srcs.flatMap((src) => fileNameOf(src) ?? []));

  return srcs.map((src) => {
    if (!isFileHref(src)) return src;

    // A reference that names no plain file is a failure, never a source to load.
    const name = fileNameOf(src);
    return name === null ? null : urls.get(name);
  });
}

type FileSrcProps = {
  src: string | undefined;
  /** Draws the picture from the source it can load. Nothing is drawn while a link is asked for, or when it fails. */
  children: (src: string) => ReactNode;
};

/**
 * Draws a picture from a source that may be a file reference. Every renderer of pictures goes
 * through this, so none of them knows files exist.
 */
export const FileSrc: FC<FileSrcProps> = ({ src, children }) => {
  const [resolved] = useFileSources(src === undefined ? [] : [src]);

  return typeof resolved === "string" ? children(resolved) : null;
};
