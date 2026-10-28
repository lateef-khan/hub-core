# Linked apps are plugs, not named in Hub Core

Hub Core first knew two outside apps by name: the Desk and the CRM. The first company then swapped its CRM for an ERP, and more apps may follow. Hub Core now knows only the Desk by name, because every Hub needs it and its logic (inbox, bans, phone notes) is deep. Every other outside app is a Linked app: a plug that gives a tile, a one-click sign-in, and a way to make and turn off the Person's user there. The Implementation adds the plugs it wants, in tile order. We chose this over adding each new app next to the CRM, which would put one company's choices into the code every company shares. The CRM sign-in add-on (ADR 0003) becomes one such plug.

> Amended by ADR 0009: when ERPNext is the front door, the tile and the one-click sign-in move to ERPNext. A Linked app still makes and turns off the Person's user there (provisioning stays), and the Desk is still opened from `GET /v1/hub/desk/open`. ADR 0010 removed the Launcher and the Twenty and Frappe plugs in 0.5.0; Hub Core ships no Linked app.

> Superseded in part by ADR 0015: the C# libraries this describes are deleted. Read its ports, packages and calls as history.
