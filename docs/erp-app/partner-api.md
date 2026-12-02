# Partner API addresses

A company's API for a partner (a supplier, a dealer, a 3PL) is a whitelisted method in the company app. The framework answers
it at `/api/method/<method>`, and the framework cannot add API addresses of its own shape. So the ops kit's web server in front
of the ERP gives each such method a second, shorter address:

```text
/api/ext/<name>/v<N>/<job>   is   /api/method/<name>.v<N>.<job>
```

`/api/ext/acme/v1/stock_levels` is `/api/method/acme.v1.stock_levels`. Both addresses work.

## How the address works

`hub/erpnext/nginx/hub-nginx-entrypoint.sh` adds one nginx `rewrite` to frappe_docker's server block. It is an internal
rewrite, not a redirect: the partner sees no new address, and the method, body, query string, `Authorization` header and
the framework's answer pass through unchanged.

- Each of the three parts is lowercase letters, digits and `_` only.
- The middle part is `v` and a number (`v1`, `v12`). So the rule reaches only a versioned alias, never one of the framework's own
  methods: `/api/ext/frappe/client/get_count` is not rewritten.
- Any other address under `/api/ext` (capitals, a `-` or `.`, a fourth part, no version) goes to the framework as it is, and
  the framework answers 404.
- `/api/method`, `/api/resource` and `/api/v2` are not changed.

`tests/ops-kit/api-ext-test.sh` runs the entrypoint in nginx on frappe_docker's own template and checks all of this.

## Add an endpoint

The company app gives its whitelisted function an alias named `<name>.v<N>.<job>` in `override_whitelisted_methods`, in
its `hooks.py`:

```python
override_whitelisted_methods = {
	"acme.v1.stock_levels": "acme_custom.partners.api.stock_levels",
}
```

```python
# acme_custom/partners/api.py
@frappe.whitelist(methods=["GET"])
def stock_levels(item_code):
	...
```

The partner calls `/api/ext/acme/v1/stock_levels?item_code=P-1` and signs in as for any framework API call (an API key
`Authorization: token <key>:<secret>`, or an OAuth `Bearer` token). The framework checks the key and the function's own rights.

- The alias is a new key, so it does not replace a method of `hub_erp` (see
  [The company app's hooks](company-hooks.md)).
- Pick `<name>` for the company or the partner, not the name of an installed app.
- A change that breaks a partner gets a new version: add `acme.v2.stock_levels` next to `acme.v1.stock_levels`, and take
  out v1 only when no partner calls it.

A company that runs its own web server in front of the ERP, outside the ops kit, adds the same line to its server block:

```nginx
rewrite ^/api/ext/([a-z0-9_]+)/(v[0-9]+)/([a-z0-9_]+)$ /api/method/$1.$2.$3 last;
```
