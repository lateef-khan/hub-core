# The company owns its Desk image

Each company builds and runs its own Chatwoot image; Hub Core only uses the standard Chatwoot API. Hub Core ships the files a company copies into that image under `desk-image/`. The public contact guard is required: without it, a stranger can attach a caller to someone else's contact through Chatwoot's public API. The Hub glue (framing, redirect to the Hub login, `/hub/sign-out`) is optional. We chose this over Hub Core shipping a finished Chatwoot image, so each company controls its own Chatwoot version and branding.
