# Who may ask, and the AI agents

Who may call [`track`](index.md), and how a company lets an AI agent track a parcel.

`track` allows a role with the custom right `tracking_lookup` on Delivery Note (the Permission Type
`delivery_note_tracking_lookup`, which ships with Hub Core), or a person who may read Delivery Note. An AI agent's user
needs `tracking_lookup` itself, even when its role reads Delivery Notes, so unticking it stops the agent. The right reads
no Delivery Note: the answer holds only the parcel's status and its carrier.

To let an agent track a parcel (see [AI agent rights](../ai-agent-rights/index.md)):

1. Give the connection of the agent the ERP tool `call_method` (`agents.yaml`).
2. Tick `tracking_lookup` for the agent's role, `Hub AI <agent>`, on Delivery Note in Role Permission Manager. A
   An Agno agent's entry of `hub_erp_agents` may name it in its `rights` instead ([First rights](../ai-agent-rights/first-rights.md)).
3. Add a line to the agent's prompt, such as: "To track a parcel, call `call_method` with method
   `hub_erp.shipping.tracking.api.track` and args `{"tracking_number": "<the number>"}`. Say the `status`, the
   `estimated_delivery` and the `last_update`, and give the `link`. When there is a `failure`, say its `message`."

`call_method` calls any whitelisted method; see [AI agent rights](../ai-agent-rights/index.md) for what that means.
