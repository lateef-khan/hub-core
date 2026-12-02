# Hub Core

The shared base for a company's staff and customer hub. Hub Core is the same for every company. Each company builds its own Implementation on top of it.

## Language

### Product

**Hub**:
The whole product a company runs: the staff chat, the customer widget, and the links to the Desk and the Linked apps. A company puts its ERP in front of it as the front door: staff sign in to the ERP, and the Hub is the engine behind it.
_Avoid_: portal, app

**Hub Core**:
The part of the Hub that is the same for every company.
_Avoid_: framework, platform, base

**Implementation**:
One company's Hub, built on Hub Core. A company's Hub is an Implementation.
_Avoid_: tenant, customer, plugin, flavour

### Outside apps

**Linked app**:
An outside app a Person opens from the ERP, the front door, with their own sign-in there, such as the CRM or the ERP. Each Implementation chooses its Linked apps; Hub Core does not name them.
_Avoid_: plugin, integration, slot (in product language)

**Desk**:
The help desk where staff answer customers. It is Chatwoot.
_Avoid_: inbox, support app

**CRM**:
A Linked app for customer records.
_Avoid_: contacts app

**ERP**:
A Linked app for stock, orders and service work, such as ERPNext.
_Avoid_: ERPNext (in product language), back office

**Agent**:
An AI assistant that runs on Open WebUI and answers in the chat or on the phone.
_Avoid_: bot, assistant

**Phone System**:
The company's telephone service, which the Hub uses to take, transfer, and log calls. Each Implementation plugs in its own. The phone feature names GoTo; this term stays for the general idea.
_Avoid_: PBX

### Access

**Person**:
A staff member who signs in, to the Hub or to the Implementation's ERP.
_Avoid_: user (say "Desk user" or "ERP user" for the other apps' records), account, staff user

**Visitor**:
A customer who chats through the widget without signing in.
_Avoid_: guest, anonymous user, customer (in Hub Core)

**Role choice**:
The ERP roles one Hub Core screen or action uses, such as the roles that open Field Service. Hub Core gives a default, and the Implementation names its own.
_Avoid_: role mapping, role setting

### Tax

**Tax service**:
An outside service the ERP asks for the sales tax of a quote, an order or an invoice, from the ship-to address and the goods. Each Implementation chooses its provider in Tax Service Settings, and an app can add one. Each company has its own row there (its own login, Company Code and Tax Account), so a company with no row keeps the ERP's own taxes.
_Avoid_: tax engine, tax integration

**Tax Account**:
The ERP account of the tax row, one for each company (an ERP account belongs to one company). A document with a row on its company's Tax Account is priced by the Tax service, and the amount goes into that row.
_Avoid_: tax switch, tax head

**Tax Group**:
A kind of goods the Tax service taxes alike, with one Tax Code for the chosen provider. An Item or an Item Group names it.
_Avoid_: tax category (the ERP's own record), product tax code

### Background work

**Merged job**:
A background job that many requests share; requests that come while it waits or runs join it.
_Avoid_: queue, batch job, debounced job

**Integration Request**:
The framework's own record of one call to another system: its service, Request ID, data, status, error and the document it is for. The framework clears it after 90 days, so it is a log: what must last lives on the business document. A failed one whose service has a retry shows Retry, which calls again under the same Request ID.
_Avoid_: request log, sync log, a log DocType of our own

### Selling

**Price floor**:
The lowest price a Sales Order or Quotation line may have: the item's price on the Floor Price List of the order's price list. Staff may type any price at or above it.
_Avoid_: minimum price, price limit

**Quick Price**:
The drop-down on a Sales Order or Quotation line that picks a price list and fills the line's Rate with the item's price on it.
_Avoid_: price tier, price level

**State code**:
What an address keeps in its State field: the part of the ISO 3166-2 code after the country (`TX` for `US-TX`). The drop-down shows the name (Texas) and keeps the code.
_Avoid_: state abbreviation, region

### Shipping

**Partner send**:
Some lines of one Sales Order sent to a Partner point's partner: a draft Delivery Note, the ERP's own shipping document, whose name is the reference the partner keeps. Where it stands (Sent, Refused and the rest) is on the note; a cancelled send is the discarded note and a shipped one the submitted note. Each send or cancel call of it is an Integration Request.
_Avoid_: partner request, fulfillment order, Partner Request record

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
