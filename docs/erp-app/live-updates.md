# Live updates and the framework 16.54

A new comment, a changed document and a progress bar show on an open ERP page through the framework's
realtime server (socket.io). Without it they show only after a refresh.

The framework's realtime server refuses a browser whose `Host` and `Origin` host names differ ("Invalid origin"). frappe_docker's
nginx template sends `Host $host`, the address the visitor typed, and builds `Origin` from `FRAPPE_SITE_NAME_HEADER`.
That variable's default is `$host`, so they agree, but only for a site named after its domain (frappe_docker's
[environment variables](https://frappe.github.io/frappe_docker/02-setup/04-env-variables.html) say to set it "when
accessing by IP or need explicit site name"). The ops kit names the site `erp` and sets `FRAPPE_SITE_NAME_HEADER` to
`erp`, so the two never agreed. The same trouble is known on the
[framework forum](https://discuss.frappe.io/t/sitename-different-than-hostname-in-docker-setup/61233).

Then the realtime server asks the framework who the user is. Before the framework 16.54 it called the `Origin` address itself, with no site
name, so the address had to be reachable from inside Docker and lead to the right site. A public name can fail (a
tunnel, a login page such as Cloudflare Access, no route out), and a fixed internal name breaks a company with two sites
on one bench. The framework 16.54 ([frappe/frappe#40312](https://github.com/frappe/frappe/pull/40312)) reads `webserver_host`
and `webserver_port` from `common_site_config.json`, and sends the socket's `X-Frappe-Site-Name`. Hub Core uses both:

- The ops kit's `configurator` sets `webserver_host` = `backend` and `webserver_port` = `8000` on every `up`, unless the file
  has them. The call goes straight to gunicorn, which picks the site from the header. Hub Core pins the framework
  `v16.54.0` (`FRAPPE_BRANCH` in `hub/erpnext/build.sh`) for this; 16.52 and older do not read the keys. The ERP tag
  stays: `v16.50.0` needs the framework `>=16.50.0,<17.0.0`.
- `hub/erpnext/nginx/hub-nginx-entrypoint.sh` changes one line of frappe_docker's `/socket.io` block: `Origin` is
  `$proxy_x_forwarded_proto://$host`. `Host` and `X-Frappe-Site-Name` stay stock.

No site name or host name is written in Hub Core. A company that serves two sites from one frontend sets
`FRAPPE_SITE_NAME_HEADER` to a nginx variable from its `map $host $frappe_site`, and each visitor's socket joins
that visitor's site. A company that builds its own image outside the ops kit needs the same three things: the framework 16.54
or newer, the two keys (`bench set-config -g webserver_host backend` and `bench set-config -gp webserver_port 8000`), and an
`Origin` that matches `Host`.
