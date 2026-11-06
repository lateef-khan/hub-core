// License: MIT
// The screens, by the address: `/field-service` is the job list and `/field-service/<job>` is one job (a technician's or a
// contractor user's, `JobScreen`). A contractor user has more: `/orders` (Purchase Orders), `/invoices` and `/invoices/<invoice>`, and
// `/more` (the user menu, on a phone). The router sends anyone else away from those (main.js, `CONTRACTOR_ROUTES`).
import InvoiceScreen from "./components/InvoiceScreen.vue";
import InvoicesPage from "./components/InvoicesPage.vue";
import JobScreen from "./components/JobScreen.vue";
import JobsPage from "./components/JobsPage.vue";
import MorePage from "./components/MorePage.vue";
import OrdersPage from "./components/OrdersPage.vue";

export const routes = [
	{ path: "/", name: "jobs", component: JobsPage },
	{ path: "/orders", name: "orders", component: OrdersPage },
	{ path: "/invoices", name: "invoices", component: InvoicesPage },
	{ path: "/invoices/:name", name: "invoice", component: InvoiceScreen, props: (route) => ({ name: route.params.name }) },
	{ path: "/more", name: "more", component: MorePage },
	{ path: "/:job", name: "job", component: JobScreen, props: (route) => ({ task: route.params.job }) },
];
