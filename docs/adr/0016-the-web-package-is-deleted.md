# The web package is deleted

Hub Core's React web package, `@lateef-khan/hub-core-web` (`web/`), is gone, with its npm build, lint, test and publish steps in CI and in the release workflow, its OpenAPI file and its generated API client. The last release that has it is v0.16.0.

The package was the front end of the C# libraries. Its sign-in gate and its API client called routes that only those libraries served (`/v1/me`, `/v1/threads`, `/v1/feedback`, `/v1/public/widget/settings`, `/v1/hub/{app}/open`). ADR 0015 deleted the libraries, so those routes are gone, and the one Implementation that used the package had already dropped it. The chat now runs in Open WebUI, and the customer chat box is Chatwoot's web chat.

The ops kit no longer checks the version of the npm package, and the release publishes the images only. The ERPNext app's own pages in `erp-app/hub_erp/frontend` are a different thing and stay.

The owner chose to delete it over keeping it for a later web app, because a package whose routes nothing serves can only mislead. Git history keeps it.

The ADRs before this one that name the web package, its components or its routes describe the deleted front end. Read those parts as history.
