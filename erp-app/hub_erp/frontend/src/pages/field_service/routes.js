// License: MIT
// The two screens, by the address: `/field-service` is the job list and `/field-service/<job>` is one job.
import JobView from "./components/JobView.vue";
import JobsPage from "./components/JobsPage.vue";

export const routes = [
	{ path: "/", name: "jobs", component: JobsPage },
	{ path: "/:job", name: "job", component: JobView, props: (route) => ({ task: route.params.job }) },
];
