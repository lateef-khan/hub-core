import { createElement, type ReactNode } from "react";
import { createLibrary } from "@openuidev/react-lang";
import { openuiLibrary } from "@openuidev/react-ui";
import { openuiChatLibrary } from "@openuidev/react-ui/genui-lib";

import { FileSrc, useFileSources } from "@/features/threads/files/FileSrc";

const components = {
  ...openuiLibrary.components,
  ...openuiChatLibrary.components,
};

type Drawn<P> = { props: P };
type Picture = Drawn<{ src?: string | undefined }>;
type Gallery = Drawn<{ images?: { src: string }[] | undefined }>;
type Listing = Drawn<{ items?: Drawn<{ image?: { src: string } | undefined }>[] | undefined }>;

/** Draws the package's own component, handed a source it can load. */
function Original({ base, args }: { base: Drawn<unknown>; args: unknown }): ReactNode {
  return createElement(
    (base as unknown as { component: (a: unknown) => ReactNode }).component,
    args as object,
  );
}

function PictureOf({ base, args }: { base: unknown; args: Picture }) {
  return (
    <FileSrc src={args.props.src || undefined}>
      {(src) => (
        <Original base={base as Drawn<unknown>} args={{ ...args, props: { ...args.props, src } }} />
      )}
    </FileSrc>
  );
}

function GalleryOf({ base, args }: { base: unknown; args: Gallery }) {
  const images = args.props.images ?? [];
  const resolved = useFileSources(images.map((image) => image.src));
  const drawable = images.flatMap((image, at) => {
    const src = resolved[at];
    return typeof src === "string" ? [{ ...image, src }] : [];
  });

  return drawable.length === 0 ? null : (
    <Original
      base={base as Drawn<unknown>}
      args={{ ...args, props: { ...args.props, images: drawable } }}
    />
  );
}

/** A list's item thumbnails. One that is pending or refused is drawn without its picture. */
function ListOf({ base, args }: { base: unknown; args: Listing }) {
  const items = args.props.items ?? [];
  const resolved = useFileSources(items.map((item) => item?.props?.image?.src ?? ""));
  const drawable = items.map((item, at) => {
    const src = resolved[at];
    const image = item?.props?.image;
    if (!image) return item;
    return {
      ...item,
      props: { ...item.props, image: typeof src === "string" ? { ...image, src } : undefined },
    };
  });

  return (
    <Original
      base={base as Drawn<unknown>}
      args={{ ...args, props: { ...args.props, items: drawable } }}
    />
  );
}

/**
 * The package's component, with its picture sources passed through `FileSrc` first, so a picture
 * of a thread's file is asked for when it is drawn. The name, schema and description are the
 * package's own, and the skill the model reads is unchanged.
 */
function viaFiles<C extends { component: unknown }>(
  base: C,
  wrapper: typeof PictureOf | typeof GalleryOf | typeof ListOf,
): C {
  return {
    ...base,
    component: (args: never) => createElement(wrapper as never, { base, args }),
  };
}

/**
 * The single vocabulary the Renderer draws and the skill teaches, built from
 * the pinned packages at import time.
 *
 * The chat library's `Card` root, `FollowUpBlock`, `ListBlock`, and
 * `SectionBlock` win over the full library's versions; `Stack` and `Modal`
 * survive from the full library so stored `root = Stack(...)` history still
 * draws. The components that draw a picture from a source draw it through `FileSrc`.
 */
export const hubChatLibrary = createLibrary({
  components: Object.values({
    ...components,
    Image: viaFiles(components.Image, PictureOf),
    ImageBlock: viaFiles(components.ImageBlock, PictureOf),
    ImageGallery: viaFiles(components.ImageGallery, GalleryOf),
    ListBlock: viaFiles(components.ListBlock, ListOf),
  }),
  root: "Card",
  id: "hub-chat",
});
