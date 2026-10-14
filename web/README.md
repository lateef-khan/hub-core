# @hub-core/web

The Hub web parts: the staff chat, the customer widget, and what they share. The Implementation
owns the Vite app and mounts these parts; this package never knows how a Caller signs in.

## Use

Wrap the parts in `HubAuthProvider` and give it the Implementation's sign-in:

```tsx
import { HubAuthProvider } from "@hub-core/web";
import "@hub-core/web/style.css";

<HubAuthProvider
  getToken={({ refresh }) => myAuth.accessToken({ refresh })}
  caller={caller}
  signOut={myAuth.signOut}
  loginUrl={(returnTo) => `/login?returnTo=${encodeURIComponent(returnTo)}`}
>
  ...
</HubAuthProvider>;
```

Every Hub part reads `useHubAuth().fetch`, which adds the bearer token and retries a 401 once with
`getToken({ refresh: true })`.

## Styles

`@hub-core/web/style.css` is the whole stylesheet: Tailwind's base, the Hub parts' utility classes,
and the theme tokens as neutral defaults. Load it once. To brand the Hub, redefine the token
variables (`--primary`, `--background`, `--radius`, ...) in `:root` and `.dark` after it loads.

If the Implementation runs its own Tailwind 4 build and wants one stylesheet instead, skip
`style.css` and let its build scan the package for class names:

```css
@import "tailwindcss";
@source "../node_modules/@hub-core/web/dist";
```

The tokens and the `@theme` colour map are in this repo at `src/theme.css`; copy them into the
Implementation's CSS in that case.

## Install

The package is on GitHub Packages. Point the scope at it and give the install a read token:

```ini
@hub-core:registry=https://npm.pkg.github.com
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
