// License: MIT
// What App.vue gives every screen: whether the sidebar layout is on, and a counter that goes up when the person taps Retry on the
// no-connection bar (a screen reads its data again when it changes).
import { inject, ref } from "vue";

export const DESKTOP = Symbol("field_service.desktop");
export const RELOADS = Symbol("field_service.reloads");

export const useDesktopLayout = () => inject(DESKTOP, ref(true));
export const useReloads = () => inject(RELOADS, ref(0));
