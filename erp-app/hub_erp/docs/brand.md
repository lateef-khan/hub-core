# Brand

`branding/` puts the company's name and logo where Frappe shows its own: System Settings and Website
Settings' app name (the page title and the "Login to" heading), the logo as Website Settings' logo,
splash, banner and favicon, and as Navbar Settings' logo. With Frappe CRM installed, FCRM Settings'
brand name, logo and favicon too. The standard email footer ("Sent via ERPNext") goes off, and the
website footer ("Built on Frappe") becomes "© <name>".

The logo File is found by its content, not its name (Frappe stores `acme-logo.png` as
`acme-logo4343a0.png`), so a second run inserts no File and makes no upload. The brand comes from the
environment keys `BRAND_NAME`, `BRAND_LOGO_FILE` and `BRAND_LOGO_PATH` (see [Environment keys](environment-keys.md#environment-keys)).
