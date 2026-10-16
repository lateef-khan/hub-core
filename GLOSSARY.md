# Hub Core

The shared base for a company's staff and customer hub. Hub Core is the same for every company. Each company builds its own Implementation on top of it.

## Language

### Product

**Hub**:
The whole product a company runs: the staff chat, the customer widget, the Launcher, and the links to the Desk and the Linked apps. A company may put its ERP in front of it as the front door (ADR 0009): staff sign in to the ERP, and the Hub is the engine behind it.
_Avoid_: portal, app

**Hub Core**:
The part of the Hub that is the same for every company.
_Avoid_: framework, platform, base

**Implementation**:
One company's Hub, built on Hub Core. Spirit AI is an Implementation; it calls its server the Spirit AI server.
_Avoid_: tenant, customer, plugin, flavour

**Launcher**:
The one window where a Person reaches every staff app, each app shown in its own frame or tab. Where the Implementation's ERP is the front door (ADR 0009), the ERP's own Apps screen is that window and the Hub draws none.
_Avoid_: hub page, shell, home, dashboard

### Outside apps

**Linked app**:
An outside app a Person opens from the Launcher, or from the ERP when it is the front door, with their own Linked user there, such as the CRM or the ERP. Each Implementation chooses its Linked apps; Hub Core knows none of them by name.
_Avoid_: plugin, integration, slot (in product language)

**Desk**:
The help desk where staff answer customers. It is Chatwoot.
_Avoid_: inbox, support app

**CRM**:
A Linked app for customer records, such as Frappe CRM or Twenty.
_Avoid_: Frappe CRM, Twenty (in product language), contacts app

**ERP**:
A Linked app for stock, orders and service work, such as ERPNext.
_Avoid_: ERPNext (in product language), back office

**Agent**:
An AI assistant that runs on AgentCore and answers in the chat or on the phone.
_Avoid_: bot, assistant

**Phone System**:
The company's telephone service, which the Hub uses to take, transfer, and log calls. Each Implementation plugs in its own.
_Avoid_: GoTo (in Hub Core), PBX

### Access

**Person**:
A staff member who signs in, to the Hub or to the Implementation's ERP; the one identity every Linked user hangs off.
_Avoid_: user (say "Desk user" or "ERP user" for the other apps' records), account, staff user

**Visitor**:
A customer who chats through the widget without signing in.
_Avoid_: guest, anonymous user, customer (in Hub Core)

**Caller**:
Whoever sends a request to the Hub: a Person or a Visitor. The Implementation decides who the Caller is.
_Avoid_: user, principal, account

**Permission**:
A named right to use one Hub Core feature, such as reading threads. Hub Core names its Permissions; the Implementation decides which Callers hold them.
_Avoid_: role, scope, claim

**Linked user**:
A Desk user or a Linked app's user that is recorded against a Person by its id in that app.
_Avoid_: matched user, mapped account

**Local sign-in**:
An outside app's own password login page, kept as a back door for when the front door (the Hub, or the ERP) is down. An Implementation that signs in by email link alone may turn it off.
_Avoid_: break-glass login, admin login
