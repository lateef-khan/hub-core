// License: MIT
// The two screens, by the address: `/field-service` is the job list and `/field-service/<job>` is one job (a technician's or a
// contractor user's, `JobScreen`).
import JobScreen from "./components/JobScreen.vue";
import JobsPage from "./components/JobsPage.vue";

export const routes = [
	{ path: "/", name: "jobs", component: JobsPage },
	{ path: "/:job", name: "job", component: JobScreen, props: (route) => ({ task: route.params.job }) },
];
