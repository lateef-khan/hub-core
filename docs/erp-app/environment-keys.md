# Environment keys

The company's site setup script passes each setting as an environment variable, never on a command
line. Each one comes from an `ERPNEXT_<NAME>` key of `secrets/<env>.env`, passed as `<NAME>`.

| Key | Read by | What it is |
| --- | --- | --- |
| `HUB_ERP_ENV` | `email.apply_email` | `dev` or `prod`: which `secrets/<env>.env` the settings came from. Dev may leave the SMTP keys empty |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_SENDER` | `email.apply_email` | The mail server. Prod needs all five. Dev with `SMTP_HOST` empty makes no Email Account |
| `HUB_API_KEY`, `HUB_API_SECRET` | `load_known_pair`, `site_setup.run` | The API pair the Hub holds now, if any |
| `AI_AGENTS` | `site_setup.run` (AI agents) | The agents of `agents.yaml` that sign in to the ERP, one `<agent> <variable>` line each, from `just open-webui agent-keys`. Site setup adds the agents of `hub_erp_agents` itself (see [AI agent users](ai-agent-users.md#setup)). Empty: only those, and every other agent user is turned off. Not set: the step is skipped |
| `ERPNEXT_AGENT_AUTH_<AGENT>` | `site_setup.run` (AI agents) | Every agent key line of `secrets/<env>.env`, `token <key>:<secret>`, passed under its own full name, quotes off. Empty or missing: setup makes a new pair |
| `AI_AGENT_ROTATE` | `site_setup.run` (AI agents) | One agent of `hub_erp_agents` or `AI_AGENTS` that gets a new pair even when its key line is its user's (`just erpnext agent-key-rotate`). An agent the list lacks stops setup before any change. Blank: none |
| `AGNO_URL`, `ASK_AI_AGENT` | `site_setup.run` (Agno) | The stack's Agno (`http://agno:7777`, set when the stack has `agno/agents/`) and the agent `agno/agents/` names as `ASK_AI` (`just agno ask-ai`), set by the setup script, not by a key. The address alone: the ERP [runs agents by name](../agno/erp-jobs.md) on Agno, and the Ask AI chat is connected; the agent is the one the chat offers first ([Ask AI: the agent in Agno](ask-ai/agno.md)) |
| `BRAND_NAME`, `BRAND_LOGO_FILE` | `site_setup.run` (brand) | The company's name and the logo's file name, from the company's `brand/brand.env`. Both needed |
| `BRAND_LOGO_PATH` | `site_setup.run` (brand) | Where the setup script copied the logo inside the container. Needed |
| `BRAND_ACCENT`, `BRAND_GRAY` | `site_setup.run` (brand) | The theme of the Desk and the sign-in page, from `brand/brand.env`: a Radix Colors accent scale and gray scale, by name (see [Brand: Theme](brand.md#theme)). Both or neither; empty, Website Settings' Accent and Gray are left as they are. A name that is not a Radix scale stops setup |
| `S3_BUCKET` | `site_setup.run` (S3) | The bucket for attachments and backups. Empty: files stay on the site's volume (prod warns). Read only with the S3 app installed |
| `S3_ENDPOINT_URL`, `S3_REGION`, `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY` | `site_setup.run` (S3) | The bucket's endpoint, region and key. Needed when `S3_BUCKET` is set |
| `S3_BACKUP_RETENTION_DAYS`, `S3_BACKUP_CRON` | `site_setup.run` (S3) | Days the bucket keeps a daily backup (1 or more), and when the backup runs (cron, site time). Empty: 30 and `0 2 * * *` |

The brand keys are not secrets: the setup script reads them from the company's `brand/` folder, not
from `secrets/<env>.env`. A missing key stops setup with its name: `ERPNEXT_<NAME> must be set in
secrets/<env>.env.`, or `<NAME> is empty.` for a brand key.
