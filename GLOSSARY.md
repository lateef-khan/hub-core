# Hub Core

The shared base for a company's staff and customer hub. Hub Core is the same for every company. Each company builds its own Implementation on top of it.

## Language

### Product

**Hub**:
The whole product a company runs: the staff chat, the customer widget, the Launcher, and the links to the Desk and the CRM.
_Avoid_: portal, app

**Hub Core**:
The part of the Hub that is the same for every company.
_Avoid_: framework, platform, base

**Implementation**:
One company's Hub, built on Hub Core. Spirit AI is an Implementation.
_Avoid_: tenant, customer, plugin, flavour

**Launcher**:
The one window where a Person reaches every staff app, each app shown in its own frame or tab.
_Avoid_: hub page, shell, home, dashboard

### Outside apps

**Desk**:
The help desk where staff answer customers. It is Chatwoot.
_Avoid_: inbox, support app

**CRM**:
The customer records app. It is Twenty, either the company's own instance or one the Hub sets up.
_Avoid_: Twenty (in product language), contacts app

**Agent**:
An AI assistant that runs on AgentCore and answers in the chat or on the phone.
_Avoid_: bot, assistant

**Phone System**:
The company's telephone service, which the Hub uses to take, transfer, and log calls. Each Implementation plugs in its own.
_Avoid_: GoTo (in Hub Core), PBX

### Access

**Person**:
A staff member who signs in to the Hub; the one identity every Linked user hangs off.
_Avoid_: user (say "Desk user" or "CRM user" for the other apps' records), account, staff user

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
A Desk user or CRM user that is recorded against a Person by its id in that app.
_Avoid_: matched user, mapped account

**Local sign-in**:
An outside app's own password login page, kept as a back door for when the Hub is down.
_Avoid_: break-glass login, admin login
