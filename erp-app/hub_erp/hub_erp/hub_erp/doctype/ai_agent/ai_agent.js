// License: MIT
frappe.ui.form.on("AI Agent", {
	refresh(frm) {
		if (frm.doc.service !== "Agno" || frm.doc.runs_on !== "Agno") {
			return;
		}

		frm.add_custom_button(__("Run Now"), () => {
			hub_erp.data.act("hub_erp.ai_agents.schedule.run_now", { agent: frm.doc.name }, { clears: ["AI Agent"] }).then((queued) => {
				frappe.show_alert({
					message: queued ? __("The run is queued. Its outcome shows under Last Run.") : __("A run of this agent is already queued or running."),
					indicator: queued ? "green" : "orange",
				});
			});
		});
	},
});
