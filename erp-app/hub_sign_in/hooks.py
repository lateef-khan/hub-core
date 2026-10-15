# License: MIT

app_name = "hub_sign_in"
app_title = "Hub Sign In"
app_publisher = "Hub Core"
app_description = "One-click sign-in and sign-out for a Frappe site framed by the Hub"
app_email = ""
app_license = "mit"

# A signed-out visitor on /login, or on an app's own page such as /crm, goes to the Hub's sign-in page (site config `hub_login_url`).
before_request = ["hub_sign_in.signed_out_redirect.send_to_hub.send_to_hub"]
