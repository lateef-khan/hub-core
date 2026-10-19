# @lateef-khan/hub-core-web

The Hub web parts: the staff chat, the customer widget, and what they share. The Implementation
owns the Vite app and mounts these parts; this package never knows how a Caller signs in, except in `AuthGate`, the
optional gate for a host that signs Callers in through the ERP.

## Use

Wrap the parts in `HubAuthProvider` and give it the Implementation's sign-in:

```tsx
import { HubAuthProvider } from "@lateef-khan/hub-core-web";
import "@lateef-khan/hub-core-web/style.css";

<HubAuthProvider
  getToken={({ refresh }) => myAuth.accessToken({ refresh })}
  caller={caller}
  signOut={myAuth.signOut}
  loginUrl={(returnTo) => `/login?returnTo=${encodeURIComponent(returnTo)}`}
>
  ...
</HubAuthProvider>;
```

Pass stable callbacks (`useCallback`, or module-level functions): the provider rebuilds `fetch`
whenever one of its props changes.

Every Hub part reads `useHubAuth().fetch`, which adds the bearer token and retries a 401 once with
`getToken({ refresh: true })`.

Leave `getToken` out when the host signs Callers in with its own session cookie. Requests then go out
as they are, with no `Authorization` header and no retry, and the browser attaches the cookie.

## The sign-in gate

A host that signs Callers in through the ERP and adds `AddErpAccess` on the .NET side (see the
[Access section of the main README](../README.md#access)) needs no `HubAuthProvider` of its own. `AuthGate` is the
gate and the provider in one:

```tsx
import { AuthGate, ChatApp } from "@lateef-khan/hub-core-web";
import "@lateef-khan/hub-core-web/style.css";

<AuthGate title="Acme">
  <ChatApp assistantName="Acme" />
</AuthGate>;
```

- It asks `GET /v1/me` before it draws anything. With no session (401) the page goes through the host's `/signin` and
  comes back to where it was; `loginUrl` names another route (it takes `?returnUrl=`).
- A Person the ERP turned off gets a plain notice, `<title> is closed to you`, and is not sent to sign in again.
- It draws its children under a `HubAuthProvider` for the host's session cookie, with sign-out at `/signout`, so every Hub
  part inside it works. `useSignedIn()` returns the `/v1/me` answer (id, name, email, `permissions`, `agent`) for the
  host's own parts.
- `authFetch` is `fetch` that sends a 401 through the sign-in. Use it for the host's own generated client (`fetch:
authFetch` in its `createClientConfig`), so a session that ended there is handled the same way.

A host that wants its own gate does not use `AuthGate` and keeps its own `HubAuthProvider`.

## The embed script

`@lateef-khan/hub-core-web/embed.js` is the one script another site adds to put the widget's bubble on its page. It is
plain JavaScript that runs before any bundle, so the build does not bundle it: it ships as `dist/embed.js`. The Implementation
serves it beside its widget page, because the script opens `widget.html` from its own folder:

```html
<script src="https://your-host/chat/embed.js" async></script>
```

Copy it into the web app's `public/` folder at build time, from the installed package, and serve the web app from
`/chat/` (`public/` is not committed, so the copy is never a second source):

```json
"prebuild": "cp node_modules/@lateef-khan/hub-core-web/dist/embed.js public/embed.js"
```

The Visitor's key is kept on the embedding page as a first-party cookie, `hub_visitor` unless the tag names another:
`<script src="..." data-visitor-cookie="acme_visitor" async>`.

## Styles

`@lateef-khan/hub-core-web/style.css` is the whole stylesheet: Tailwind's base, the Hub parts' utility classes,
and the theme tokens as neutral defaults. Load it once. To brand the Hub, redefine the token
variables (`--primary`, `--background`, `--radius`, ...) in `:root` and `.dark` after it loads.

If the Implementation runs its own Tailwind 4 build and wants one stylesheet instead, skip
`style.css` and let its build scan the package for class names:

```css
@import "tailwindcss";
@source "../node_modules/@lateef-khan/hub-core-web/dist";
```

The tokens and the `@theme` colour map ship on their own as `@lateef-khan/hub-core-web/theme.css`; import that
in the Implementation's CSS in place of `style.css`:

```css
@import "@lateef-khan/hub-core-web/theme.css";
```

`style.css` also carries Tailwind's preflight and the global `*` and `body` base rules, so a page that
only embeds the widget will be restyled by it.

## Install

Peer dependencies: `react`, `react-dom`, `@tanstack/react-query`, `@assistant-ui/react` and
`@assistant-ui/core`. They share React context with the Implementation (its own `QueryClientProvider`,
its own assistant-ui runtime), so the Implementation's single copy must be the one the package uses.

The package is on GitHub Packages. Point the scope at it and give the install a read token:

```ini
@lateef-khan:registry=https://npm.pkg.github.com
//npm.pkg.github.com/:_authToken=${NODE_AUTH_TOKEN}
```

`@openuidev/react-headless` and `@openuidev/react-ui` peer `zustand@^4`, while assistant-ui runs
`zustand@5`. One zustand 5 copy satisfies both at runtime, but npm reports a peer conflict, so the
Implementation's `.npmrc` needs `legacy-peer-deps=true` (this folder's `.npmrc` has it).

## Develop

```sh
npm ci
npm run format:check && npm run lint && npm test && npm run build
```

`ajv` is a direct dev dependency on purpose: `vite-plugin-dts` needs ajv 8, ESLint needs ajv 6, and
under `legacy-peer-deps` npm would otherwise hoist ajv 6 for both.

The API client under `src/api/` is generated, not committed. `npm test` and `npm run build` write it
from `openapi/hub.json` (`npm run gen:api`). That file is written by the .NET test
`OpenApiDocumentTests` from the routes Hub Core maps, and is committed; change a route, run
`dotnet test tests/HubCore.Tests`, and commit the new `hub.json`. A part never calls the client on
its own: it makes one with `createApiClient(useHubAuth().fetch)` (or `useHubApiClient()`) and passes
it as `client`.
