import type { ReactNode } from "react";

export type LauncherAppProps = {
  /** The Hub's name, as the banner and the drawer show it. */
  title: string;
  /** Tells a Person whose access was removed whom to ask. */
  adminHint: ReactNode;
  /** Shows the "access removed" page in place of the apps. The Implementation knows when that is. */
  accessRemoved?: boolean;
  /** The path, on each app's origin, of the page that ends the Person's session there. */
  signOutPath?: string;
  /** The browser-storage key that remembers the one-time Desk alerts hint was dismissed. */
  deskHintKey?: string;
};
