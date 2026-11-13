# Hub Core

The shared base for a company's staff and customer hub. Hub Core is the same for every company. Each company builds its own Implementation on top of it.

## Language

### Product

**Hub**:
The whole product a company runs: the staff chat, the customer widget, and the links to the Desk and the Linked apps. A company puts its ERP in front of it as the front door (ADR 0009): staff sign in to the ERP, and the Hub is the engine behind it.
_Avoid_: portal, app

**Hub Core**:
The part of the Hub that is the same for every company.
_Avoid_: framework, platform, base

**Implementation**:
One company's Hub, built on Hub Core. Spirit AI is an Implementation; it calls its server the Spirit AI server.
_Avoid_: tenant, customer, plugin, flavour

### Outside apps

**Linked app**:
An outside app a Person opens from the ERP, the front door (ADR 0009), with their own Linked user there, such as the CRM or the ERP. Each Implementation chooses its Linked apps; Hub Core knows none of them by name.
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
An AI assistant that runs on Open WebUI and answers in the chat or on the phone.
_Avoid_: bot, assistant

**Phone System**:
The company's telephone service, which the Hub uses to take, transfer, and log calls. Each Implementation plugs in its own.
_Avoid_: GoTo (in Hub Core), PBX

**Answer feedback**:
A Person's thumbs up or down on one answer of an Agent, with the reasons and note they give for a thumbs down. Hub Core takes it in the chat and hands it to the Implementation, which keeps it.
_Avoid_: rating, review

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
A named right, such as running the admin Agent or opening the Desk. The Implementation names its Permissions and says which ERP roles give them (ADR 0011).
_Avoid_: role, scope, claim

**Role choice**:
The ERP roles one Hub Core screen or action uses, such as the roles that open Field Service. Hub Core gives a default, and the Implementation names its own (ADR 0021).
_Avoid_: role mapping, role setting

**Linked user**:
A Desk user or a Linked app's user that is recorded against a Person by its id in that app.
_Avoid_: matched user, mapped account

**Local sign-in**:
An outside app's own password login page, kept as a back door for when the front door (the Hub, or the ERP) is down. An Implementation that signs in by email link alone may turn it off.
_Avoid_: break-glass login, admin login

### Tax

**Tax service**:
An outside service the ERP asks for the sales tax of a quote, an order or an invoice, from the ship-to address and the goods. Each Implementation chooses its provider in Tax Service Settings, and an app can add one. Each company has its own row there (its own login, Company Code and Tax Account), so a company with no row keeps ERPNext's own taxes.
_Avoid_: tax engine, tax integration

**Tax Account**:
The ERP account of the tax row, one for each company (an ERP account belongs to one company). A document with a row on its company's Tax Account is priced by the Tax service, and the amount goes into that row.
_Avoid_: tax switch, tax head

**Tax Group**:
A kind of goods the Tax service taxes alike, with one Tax Code for the chosen provider. An Item or an Item Group names it.
_Avoid_: tax category (ERPNext's own record), product tax code

### Background work

**Merged job**:
A background job that many requests share; requests that come while it waits or runs join it.
_Avoid_: queue, batch job, debounced job

### Selling

**Price floor**:
The lowest price a Sales Order or Quotation line may have: the item's price on the Floor Price List of the order's price list. Staff may type any price at or above it.
_Avoid_: minimum price, price limit

**Quick Price**:
The drop-down on a Sales Order or Quotation line that picks a price list and fills the line's Rate with the item's price on it.
_Avoid_: price tier, price level

### Field service

**Field Service**:
The one page where a Technician or a Contractor works their Jobs. It lives in the ERP, at `/field-service`, and a Person opens it from the "Field Service" row of the ERP's portal menu.
_Avoid_: portal, contractor portal, technician app, My visits

**Technician**:
A Person on the company's own staff who does Jobs at customers' sites.
_Avoid_: engineer, field agent

**Contractor**:
An outside company that does Jobs for the company, and signs in to Field Service with its own sign-in.
_Avoid_: vendor, subcontractor, supplier (in product language)

**Contractor user**:
A person at a Contractor whom the office added to the Contractor's sign-in list. They sign in to Field Service with their own sign-in and see all of their Contractor's Jobs.
_Avoid_: vendor user, supplier user, portal user (in product language)

**Job**:
One piece of work at a customer's site that is given to a Technician or a Contractor. The ERP keeps it as a visit, a Task.
_Avoid_: visit (in Field Service), ticket, work order, appointment

**Offer**:
A Job that is offered to a Contractor, who may accept or decline it. The office makes an Offer when it books a Contractor, and a rule can make one by itself. The Job is the Contractor's only after an accept.
_Avoid_: request, assignment, booking

**Result review**:
The office's check of a Contractor's finished Job before it is closed and paid.
_Avoid_: approval, sign-off
