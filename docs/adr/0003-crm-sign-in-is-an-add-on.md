# One-click CRM sign-in is an optional add-on

A company may bring its own plain Twenty. One-click sign-in from the Launcher, and creating CRM users from the Hub, need endpoints that exist only in our Twenty fork; they live in an optional add-on. With the add-on, the CRM is a Linked app (ADR 0008), added with `AddTwentyApp()`. Without it, the CRM is not a Linked app: the Implementation may give it a new-tab tile of its own (a plain Twenty does not let the Hub show it in a frame), and staff sign in to the CRM themselves. We chose this over making the fork a requirement, which would rule out an existing Twenty.

> Superseded by ADR 0009: the CRM is a tile in ERPNext, the front door, so the Hub no longer signs a Person in to it. `AddTwentyApp()` was removed in 0.5.0 (ADR 0010).
