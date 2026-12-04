# JavaScript and Vue

MUST READ BEFORE VUE IMPLEMENTATION: `.claude/skills/vue-best-practices/SKILL.md`. Our pages are JavaScript,
not TypeScript: skip its TypeScript defaults (`lang="ts"`, `vue-tsc`) and keep the rest.
MUST READ BEFORE A DESK SCRIPT (a form, list or page script): `.claude/skills/frappe-syntax-clientscripts/SKILL.md`
and `.claude/skills/frappe-impl-clientscripts/SKILL.md`.
When a skill and this page disagree, this page wins.

For the Desk scripts (`public/js/`), the UI kit pages (`frontend/`) and the website scripts. No formatter or
style linter runs on these yet, so match the file you are in.

## Data

- A page or a script asks the server only through `hub_erp.data` (Hub Core's
  `docs/erp-app/frappe-ui-pages.md`, "Getting data"). The data call lint, `hub/ci/data_calls.mjs` (Hub Core:
  `template/hub/ci/data_calls.mjs`, which `npm run lint` runs), fails on a direct `frappe.call`,
  `frappe.xcall`, `frappe.db.*`, `$.ajax`, `fetch(` or `new QueryClient`. A direct call that must stay gets
  a `data-call-ok: <reason>` comment.

## Code

- Use `const` by default, `let` when the value changes, and never `var`. Why: `var` leaks out of its block.
- Wrap every message a person sees in `__()`. Why: text that is not wrapped is not translated.
- Business rules stay on the server ([python.md](python.md)). A script shows, asks and calls.
- Tests use Vitest. Put them in the feature's `__tests__/`, in files named `<thing>.test.js`.

## Vue

- Write single-file components with `<script setup>`.
- Follow the Vue style guide's Essential rules: multi-word component names, detailed prop definitions, a
  `key` on every `v-for`, no `v-if` on the same element as `v-for`, and scoped styles. Why: each one
  prevents a known bug.
- Name component files in PascalCase (`JobCard.vue`). Keep template expressions and computed properties
  simple: move the logic into a named function or a computed property.

## Comments

- Use JSDoc (`/** */`) only on an exported function whose name and parameters do not say it all. Use `//`
  for every other comment ([comments.md](comments.md)).
