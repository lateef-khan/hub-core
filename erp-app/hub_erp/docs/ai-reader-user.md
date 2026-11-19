# AI reader user

The company's AI tools read ERPNext as one user, `hub-ai@erp.invalid`. Site setup
(`site_setup.run.run`, step 9a) makes it, with one role, `Hub AI Reader`. Run it again at any time: it
changes nothing that is right already.

## What it is for

- The AI tools call ERPNext with this user's key, so ERPNext's own rights decide what they can read.
- An AI agent that signs in to ERPNext as itself uses its own user instead, with its own role and key and a guard
  that keeps it to reading ([AI agent users](ai-agent-users.md)).
- Public agents use this user. So the role starts with **no DocType permission row**. A DocType read
  right is granted later, one named need at a time.
- The role has desk access, because ERPNext's MCP endpoint needs it. Desk access makes the user a System
  User, so Frappe also gives it its automatic roles `All` and `Desk User`. The user can read what those
  two roles may read. **Before any agent gets ERPNext's MCP tools with this key, check those reads on a
  test site.**
- Each run sets desk access on and
  the user's one role and enabled flag again. It adds no permission row and removes none.

## The key

The key pair is kept in `secrets/<env>.env` as one line, in quotes:

```
ERPNEXT_AI_READER_AUTH="token <key>:<secret>"
```

The tools send the text inside the quotes as the `Authorization` header.

`just erpnext setup` (`site.sh`) hands the line to site setup. With a pair that is still the user's,
setup keeps it and the line stays as it is. With no line, or a pair that is not the user's, setup makes a
new pair and prints it on stdout as `AI_READER_PAIR <key> <secret>`; `site.sh` writes it into the line.
Any old pair stops working. No log line shows a key or a secret.
