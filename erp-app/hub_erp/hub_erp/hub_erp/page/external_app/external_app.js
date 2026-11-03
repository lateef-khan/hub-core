// License: MIT
// Opens one of the apps in External Apps Settings (such as Desk) in a frame under ERPNext's own
// page head: the app's icon (a click goes Home) and a menu with Open in new tab. The page has no sidebar and no dock. Which app
// is in the last part of the route; the server checks the user's roles (get_external_app).
//
// Each app's frame is built once and kept, hidden, while the user is elsewhere. Building it again on
// every visit signs the user in to the app again each time (Desk mints a new login session). The
// role check still runs on every visit, and a frame is dropped the moment the server refuses it.

frappe.pages["external-app"].on_page_load = function (wrapper) {
	const page = frappe.ui.make_app_page({
		parent: wrapper,
		title: __("App"),
		single_column: true,
		hide_sidebar: true,
		hide_dock: true,
	});
	$(wrapper).addClass("external-app-page");
	wrapper.page_obj = page;
};

frappe.pages["external-app"].on_page_show = function (wrapper) {
	const page = wrapper.page_obj;
	const route = frappe.get_route();
	const app_id = route[route.length - 1];
	const $body = $(page.body);
	// A slow answer for an app the user has already left must not draw over the one they are on.
	wrapper.current_app_id = app_id;
	const is_current = () => wrapper.current_app_id === app_id;
	const frame_of = (id) => $body.children(".external-app-frame").filter((_, el) => el.dataset.appId === id);

	$body.children(".external-app-message").remove();
	$body.children(".external-app-frame").hide();
	page.clear_menu();
	set_head(page, __("App"));

	frappe.call({
		method: "hub_erp.external_apps.apps.get_external_app",
		args: { app_id },
		// A 403 is the answer here, not an error to pop up: the page says it in place.
		silent: true,
		callback(r) {
			if (!is_current()) return;
			const app = r.message;
			set_head(page, app.title, app.logo);
			page.add_menu_item(__("Open in new tab"), () => window.open(app.url, "_blank"), true);

			const $frame = frame_of(app_id);
			if (!$frame.length) {
				$("<iframe class='external-app-frame'></iframe>")
					.attr({ src: app.url, title: app.title })
					.attr("data-app-id", app_id)
					.appendTo($body);
			} else {
				// Loads again only when the address changed (the site config's hub_url, say).
				if ($frame.attr("src") !== app.url) $frame.attr("src", app.url);
				$frame.attr("title", app.title).show();
			}
		},
		error() {
			if (!is_current()) return;
			frame_of(app_id).remove();
			set_head(page, __("No access"));
			$(`<div class="external-app-message">
				<h4>${__("You do not have access to this app.")}</h4>
				<p class="text-muted">${__("Ask an administrator to give you a role for it.")}</p>
			</div>`)
				.append(
					$(`<button class="btn btn-primary btn-sm">${__("Home")}</button>`).on("click", () =>
						frappe.set_route("/desk")
					)
				)
				.appendTo($body);
		},
	});
};

// The title area shows the app's icon, a button that goes Home. The tab title and the button's
// aria-label still name the app. An app with no icon shows its title as text.
function set_head(page, title, logo) {
	page.set_title(title);
	const $title = page.$title_area.find(".title-text");
	$title.find(".external-app-home").remove();
	if (!logo) {
		$title.css("font-size", "");
		return;
	}

	// Frappe writes the title as text into .title-text; the icon replaces that text.
	$title.text("").css("font-size", "0");
	$("<button class='external-app-home btn btn-link p-0'></button>")
		.attr("aria-label", title)
		.append($("<img class='external-app-icon'>").attr({ src: logo, alt: title }))
		.on("click", () => frappe.set_route("/desk"))
		.appendTo($title);
}
