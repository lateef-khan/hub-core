// License: MIT
// The screens, by the address: the two portal rows `/purchase-orders` and `/purchase-invoices`, and the page of one record under
// each, `/purchase-orders/<order>` and `/purchase-invoices/<invoice>`. Any other address (the page is also open at its own name,
// `/contractor_money`) opens the orders.
import InvoiceScreen from "./components/InvoiceScreen.vue";
import InvoicesPage from "./components/InvoicesPage.vue";
import OrderScreen from "./components/OrderScreen.vue";
import OrdersPage from "./components/OrdersPage.vue";

export const routes = [
	{ path: "/purchase-orders", name: "orders", component: OrdersPage },
	{ path: "/purchase-orders/:name", name: "order", component: OrderScreen, props: (route) => ({ name: route.params.name }) },
	{ path: "/purchase-invoices", name: "invoices", component: InvoicesPage },
	{ path: "/purchase-invoices/:name", name: "invoice", component: InvoiceScreen, props: (route) => ({ name: route.params.name }) },
	{ path: "/:rest(.*)*", redirect: () => ({ name: "orders" }) },
];
