# License: MIT

app_name = "hub_erp"
app_title = "Hub ERP"
app_publisher = "Hub Core"
app_description = "The ERP side of the Hub: ERPNext as the front door, the Person id, and the Hub's API user"
app_email = ""
app_license = "mit"

# The company app sets its own values in its hooks.py, under these keys (see the README):
#   hub_erp_roles          the roles that may sign in to the Hub (front_door/setup.py)
#   hub_erp_client_id      the name of the Hub's OAuth Client (front_door/setup.py)
#   hub_erp_client_name    the OAuth Client's app name, the Hub's name (front_door/setup.py)
#   hub_erp_email_account  the name of the outgoing Email Account (front_door/email.py)

# The "Login with email link" email carries `/signin?key=...`, not Frappe's own `/api/method/...` address
# (front_door/sign_in_link.py, and the email template in templates/emails/). The redirect sends the visitor,
# key and all, to Frappe's `login_via_key`, so Frappe checks the key and does the redirect after sign-in.
# The old address works as before. A 302, so no browser keeps it.
jinja = {"methods": ["hub_erp.front_door.sign_in_link.short_sign_in_link"]}
website_redirects = [
	{
		"source": "/signin",
		"target": "/api/method/frappe.www.login.login_via_key",
		"redirect_http_status": 302,
		"forward_query_parameters": True,
	},
]

# Every user gets a Person id (a UUID) that the Hub keys them by (front_door/person_id.py).
doc_events = {
	"User": {
		"before_validate": "hub_erp.front_door.person_id.give_person_id",
	}
}

# Site defaults every company wants (site_defaults/site_defaults.py): no update pop-up, and CRM's "About" hidden.
after_install = "hub_erp.site_defaults.site_defaults.apply_site_defaults"
after_migrate = "hub_erp.site_defaults.site_defaults.apply_site_defaults"
