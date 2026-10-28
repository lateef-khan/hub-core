# The Launcher shell is gone

ADR 0009 made ERPNext the front door, and the cutover is done: staff sign in to ERPNext, and its Apps screen opens the Chat and the Desk in frames. The Hub's own Launcher (the tile list, the drawer, the Hub page and its host rules) has no user left, so Hub Core 0.5.0 removes it. `AddLauncher()` becomes `AddDeskLinking()`, which keeps what the engine still needs: `LinkPerson`, the Desk users and alerts, the Desk sign-in, and `GET /v1/hub/{app}/open`.

The tile list (`GET /v1/hub/apps`), the one-click sign-in (`POST /v1/hub/{app}/sign-in`), `ILauncherTiles`, `UseHubHost`, `MapHubPage`, the web package's `LauncherApp`, the Twenty and Frappe Linked apps (`AddTwentyApp`, `AddFrappeApp`), the sign-in notes and clients behind them, and the `hub_sign_in` Frappe app go. A Linked app is still an `ILinkedApp` the Implementation registers, but Hub Core ships none: the ERP and the CRM are tiles in ERPNext, which signs the Person in itself.

We chose this over keeping the Launcher beside ERPNext, which left two shells and a sign-in path nobody used, with tests and a Frappe app to keep green.

> Superseded in part by ADR 0015: the C# libraries this describes are deleted. Read its ports, packages and calls as history.
