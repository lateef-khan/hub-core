import { useAgentContext } from "@copilotkit/vue/v2";
import { defineComponent } from "vue";

export const PAGE_DESCRIPTION = "The ERP page the person has open";

export const PageContext = defineComponent({
	props: { page: { type: String, required: true } },
	setup(props) {
		useAgentContext({ description: PAGE_DESCRIPTION, value: () => props.page });

		return () => null;
	},
});
