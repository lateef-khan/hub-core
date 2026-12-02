# Abuse limits of guest checkout

All the limits are the framework's own: `shopper.start` 30 an hour per IP address, a guest's order 20 an hour per IP address
and 3 an hour per email, and the framework's cap on new Users (`throttle_user_limit` in the site config, 60 an hour by
default). Past that cap a guest is sent to the login page; raise the number in the site config if the shop gets more
new guests an hour. The IP limits trust the address the framework reads from the proxy's `X-Forwarded-For`, so the proxy must
set it to the real client address; the cap on new Users does not depend on it. There is no captcha. The guest's email
gets one mail per order, at most 3 an hour.
