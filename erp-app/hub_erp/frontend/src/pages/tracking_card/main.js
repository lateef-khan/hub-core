// License: MIT
// The Tracking card of a Delivery Note, a Vue app built with the framework's UI kit, drawn on the form by
// public/js/delivery_note_tracking.js: `hub_erp.tracking_card.mount(host, { trackingNumber, carrier }, options)`.
// `options.call(args)` runs `hub_erp.shipping.tracking.api.track` with `args`; `options.formatDate(day)` writes a day and
// `options.formatDateTime(time)` a time as the user's (docs/erp-app/tracking/index.md, "The Tracking card").
import { mountPart } from "../../shared/mount.js";
import App from "./App.vue";

window.hub_erp = window.hub_erp || {};
window.hub_erp.tracking_card = { mount: (host, parcel, options) => mountPart(App, host, parcel, options) };
