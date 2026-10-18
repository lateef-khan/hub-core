// License: MIT
// When a user signs out of ERPNext, sign them out of the apps ERPNext frames too. Before the normal
// sign-out, load each sign-out page in a hidden frame (frappe.boot.external_apps_sign_out, set in
// external_apps/apps.py; empty while hub_url is not set) and give each a short time to finish.

frappe.provide("hub_erp");

hub_erp.SIGN_OUT_FRAME_TIMEOUT_MS = 3000;

// Resolves when the page in the hidden frame has loaded, or when the time is up.
hub_erp.load_in_hidden_frame = function (url) {
	return new Promise((resolve) => {
		const $frame = $("<iframe hidden aria-hidden='true' tabindex='-1'></iframe>").css("display", "none");
		let done = false;
		const finish = () => {
			if (done) return;
			done = true;
			$frame.remove();
			resolve();
		};
		$frame.on("load error", finish).attr("src", url).appendTo(document.body);
		setTimeout(finish, hub_erp.SIGN_OUT_FRAME_TIMEOUT_MS);
	});
};

hub_erp.fan_out_sign_out = function (urls) {
	return Promise.all(urls.map((url) => hub_erp.load_in_hidden_frame(url)));
};

// `frappe.app` is still an empty object while the startup event runs, so wrap the class's method.
$(document).on("startup", function () {
	const original_logout = frappe.Application.prototype.logout;
	frappe.Application.prototype.logout = function () {
		const urls = frappe.boot.external_apps_sign_out || [];
		if (!urls.length) return original_logout.call(this);
		frappe.confirm(__("Are you sure you want to log out?"), () => {
			this.logged_out = true;
			return hub_erp
				.fan_out_sign_out(urls)
				.then(() => frappe.call({ method: "logout" }))
				.then((r) => {
					if (!r || !r.exc) this.redirect_to_login();
				});
		});
	};
});
