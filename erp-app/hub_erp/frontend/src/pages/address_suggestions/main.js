// License: MIT
// The list of address suggestions under an Address Line 1 box: one framework UI kit part for the Desk (forms, quick entry, dialogs) and
// the shop (the guest card and Webshop's New Address pop-up). It is not a page: public/js/address_autocomplete.js decides which
// boxes get it, loads this build when a person first types in one, and calls
// `hub_erp.address_suggestions.mount(host, { input, first }, options)`.
//
// `input` is the box. `first` is `{ text, answer }`, the answer the loader already has for the text first typed. `options`:
// `suggest(text)` and `pick(id)` (Hub Core's two calls, geolocation/autocomplete/api.py), `fill(fields)` (puts a picked address
// in the fields of the same screen) and `stop()` (autocompletion is off: the page stops asking).
import { mountPart } from "../../shared/mount.js";
import App from "./App.vue";

window.hub_erp = window.hub_erp || {};
window.hub_erp.address_suggestions = { mount: (host, props, options) => mountPart(App, host, props, options) };
