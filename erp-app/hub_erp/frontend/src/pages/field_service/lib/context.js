// License: MIT
// What App.vue gives every screen: a counter that goes up when the person taps Retry on the no-connection bar (a screen reads its
// data again when it changes).
import { inject, ref } from "vue";

export const RELOADS = Symbol("field_service.reloads");

export const useReloads = () => inject(RELOADS, ref(0));
