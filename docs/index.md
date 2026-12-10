# Hub Core docs

Hub Core is the part of the Hub that is the same for every company: the files a company's Desk and ERP
images copy in, the `hub-agents` program (the chats, phone, knowledge search, the call log and staff
sign-in), and the server tooling. The packages, the images and how a company uses them are in the
[README](../README.md). Terms are in [GLOSSARY.md](../GLOSSARY.md).

Start here, then open only the area and the page you need.

## Conventions

- [Shared conventions](../template/hub/conventions/index.md): how code is written in Hub Core and in every
  company repo, one page per topic (all code, names, comments, taste, Python, JavaScript, tests, the ERP,
  UI, outside data), and when to read each. Copier ships them to a company repo's `hub/conventions/`
- [Hub Core's own conventions](conventions/index.md): the shapes Hub Core owns, and Rust

## Areas

- [CI](ci/index.md): what the workflows check, the two runner kinds and how to switch between them, the check that keeps the images private, and the Rust job
- [SonarQube new-code check](sonarqube.md): `scripts/sonar-new-code.py`, what it scans and skips, the check project and its set-up
- [Agno](agno/index.md): Agno's AgentOS server next to Open WebUI: its image, `agno-image/`, the company image built from it with the ERP's, Agno as a service of the ERP app, and the company's own agents in its ERP app
- [The ERP app](erp-app/index.md): `hub_erp`, the framework app that makes the ERP the front door and sets up the company's site: sign-in, site setup, items, the shop, shipping, purchasing and service
- [Open WebUI files](open-webui/index.md): the filters and tools Hub Core gives every company's Open WebUI, the doc router and the doc head format it reads
- [Secrets](secrets/index.md): every key of Hub Core's `hub/secrets/hub.example.env`: who fills it or makes it, what it is for, and its dev default
- [Rust](rust/index.md): the `hub-agents` program and its features (chat, phone, knowledge search, the call log, staff sign-in, setup), their settings and how each works

How to write and split a doc is in [CLAUDE.md](CLAUDE.md).
