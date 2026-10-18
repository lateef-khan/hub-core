# License: MIT

app_name = "hub_erp"
app_title = "Hub ERP"
app_publisher = "Hub Core"
app_description = (
	"The ERP side of the Hub: ERPNext as the front door, the Person id, the Hub's API user, and site setup"
)
app_email = ""
app_license = "mit"

# The company app sets its own values in its hooks.py, under these keys (see the README):
#   hub_erp_roles          the roles that may sign in to the Hub (front_door/setup.py)
#   hub_erp_client_id      the name of the Hub's OAuth Client (front_door/setup.py)
#   hub_erp_client_name    the OAuth Client's app name, the Hub's name (front_door/setup.py)
#   hub_erp_email_account  the name of the outgoing Email Account (front_door/email.py)
#   hub_erp_company        the setup wizard's answers: the Company and the site's region (site_setup/)
#   hub_erp_setup_steps    the company app's own setup steps, run after hub_erp's (site_setup/run.py)
#   hub_erp_module_access  the modules each role shows (module_access/); none: users' modules are left alone
#   hub_erp_first_name_usernames  True: a new user's username is their first name (usernames/)
#   hub_erp_app_drawer_entries    functions that add the company's entries to `get_apps` (app_drawer/)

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
# With `hub_erp_first_name_usernames`, a new user's username is the first name (first name + last initial
# when taken), not Frappe's `alan_rice` (usernames/apply.py). It runs before Frappe's own `validate`,
# which only fills an empty username.
# With `hub_erp_module_access`, every user's blocked modules follow their roles (module_access/apply.py).
# It runs in `validate`, after Frappe has copied a Role Profile's roles into the user, and after a
# Module Profile's rows.
doc_events = {
	"User": {
		"before_validate": [
			"hub_erp.front_door.person_id.give_person_id",
			"hub_erp.usernames.apply.give_username",
		],
		"validate": "hub_erp.module_access.apply.set_blocked_modules",
	}
}

# Site defaults every company wants (site_defaults/site_defaults.py): no update pop-up, and CRM's "About" hidden.
# `bench migrate` (every update) also applies the module map to the users that exist, so a change to the
# company's `hub_erp_module_access` reaches them without anyone saving each user.
after_install = "hub_erp.site_defaults.site_defaults.apply_site_defaults"
after_migrate = [
	"hub_erp.site_defaults.site_defaults.apply_site_defaults",
	"hub_erp.module_access.apply.apply_to_all_users",
]

# The app drawer (the apps screen and the app switcher) shows ERPNext as "ERP" and CRM as "CRM", with the
# Hub's icons (app_drawer/). `boot_session` brands the boot's `app_data`; the override brands `get_apps`
# and adds the company app's `hub_erp_app_drawer_entries`.
# The second override refuses a signed-out visitor the private files that are in S3 (s3/private_files.py).
# hub_erp owns both methods: an app that loads later and overrides one replaces hub_erp's (see the README).
boot_session = "hub_erp.app_drawer.app_brands.extend_boot"
override_whitelisted_methods = {
	"frappe.apps.get_apps": "hub_erp.app_drawer.app_brands.get_branded_apps",
	"erpnext_s3_integration.api.get_file": "hub_erp.s3.private_files.get_file",
}

# Hides Frappe's own links from the Desk (About, Frappe Support, documentation); site setup hides the
# Help menu rows (help_menu/). See "Frappe's own links" in the README.
app_include_js = ["/assets/hub_erp/js/hide_frappe_links.js"]

# Uploads to S3 go up with no ACL (s3/object_acl.py), and deleting a File keeps an S3 object another File
# still uses (s3/shared_objects.py). Both do nothing on a bench without the S3 app. Frappe serves hooks
# from its Redis cache, so a process may never import this file; these hooks run in every request and
# every background job. `bench execute` runs neither, so site setup calls `install()` itself.
before_request = ["hub_erp.s3.object_acl.install", "hub_erp.s3.shared_objects.install"]
before_job = ["hub_erp.s3.object_acl.install", "hub_erp.s3.shared_objects.install"]
