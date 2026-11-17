// License: MIT
// Guest checkout in the shop (hub_erp/shop/guest/). Webshop sends a guest who adds to the cart to the login page
// (webshop/public/js/shopping_cart.js:81, 114 and 197). Here a guest's first add to the cart signs the browser in as a
// throwaway shopper (`shopper.start`), reloads, and adds the item again. From then on every page is a signed-in
// customer's, and Webshop's own cart, order and Pay pages do the rest.
//
// Three pages get one addition for a shopper (a user at @guest.invalid):
//   /cart        a "Your details" card with the email, name, phone and addresses, in place of Webshop's address
//                pickers until it is saved; "Place Order" then goes straight to the Pay step in this session.
//   /orders/<x>  the signed link that opens the order later with no password.
// Nobody else sees any of it, and a site with guest checkout off keeps Webshop's login redirect.
(function () {
	const SUFFIX = "@guest.invalid";
	const PENDING = "hub_erp_guest_pending_add";
	const API = "hub_erp.shop.guest.";
	const HIDING = "hub-guest-details-missing";
	const PAY =
		"/api/method/erpnext.accounts.doctype.payment_request.payment_request.make_payment_request";

	const user = () => frappe.session?.user || "Guest";
	const isGuest = () => user() === "Guest";
	const isShopper = () => user().toLowerCase().endsWith(SUFFIX);
	const cart = () => frappe.provide("webshop.webshop.shopping_cart");

	function start() {
		// A refusal (guest checkout off, too many requests) is "not started": the page does what Webshop does.
		return hub_erp.data
			.act(API + "shopper.start", {}, { clears: [] })
			.then((answer) => Boolean(answer?.started))
			.catch(() => false);
	}

	// Webshop's `update_cart` sends a guest to the login page. For a guest, start a shopper session, keep the
	// item, reload as the shopper and add it then. When guest checkout is off, Webshop's own method runs.
	function patchUpdateCart() {
		const shopping_cart = cart();
		const original = shopping_cart.update_cart;
		if (!original || original.hubGuest) return;
		const patched = function (opts) {
			if (!isGuest()) return original.call(this, opts);
			return start().then((started) => {
				if (!started) return original.call(this, opts);
				sessionStorage.setItem(
					PENDING,
					JSON.stringify({
						item_code: opts.item_code,
						qty: opts.qty,
						additional_notes: opts.additional_notes,
					})
				);
				window.location.reload();
			});
		};
		patched.hubGuest = true;
		shopping_cart.update_cart = patched;
	}

	function replayPendingAdd() {
		const pending = sessionStorage.getItem(PENDING);
		if (!pending || !isShopper()) return;
		sessionStorage.removeItem(PENDING);
		cart().update_cart({ ...JSON.parse(pending), callback: () => window.location.reload() });
	}

	// The product list's button decides on its own that a guest goes to the login page. A capturing listener
	// runs first and hands the click to `update_cart`.
	document.addEventListener(
		"click",
		(event) => {
			const button = event.target.closest?.(".btn-add-to-cart-list");
			if (!button || !isGuest()) return;
			event.preventDefault();
			event.stopPropagation();
			button.disabled = true;
			cart().update_cart({ item_code: button.dataset.itemCode, qty: 1 });
		},
		true
	);

	patchUpdateCart();

	// ---- /cart ------------------------------------------------------------------------------------------

	function field(name, label, type, extra) {
		const $group = $('<div class="form-group mb-2"></div>');
		$("<label class='small mb-1'></label>").text(label).appendTo($group);
		$("<input class='form-control' />")
			.attr({ name, type: type || "text", ...extra })
			.appendTo($group);
		return $group;
	}

	// The State / Province box: a drop-down of the country's states by name, holding the code (state_select.js).
	function stateField(prefix) {
		const $group = $('<div class="form-group mb-2"></div>');
		$("<label class='small mb-1'></label>").text(__("State / Province")).appendTo($group);
		$("<select class='form-control'></select>")
			.attr({ name: prefix + "_state", autocomplete: prefix + " address-level1" })
			.appendTo($group);
		return $group;
	}

	function placeFields(prefix, countries, country) {
		const $box = $("<div></div>").attr("data-place", prefix);
		$box.append(field(prefix + "_line1", __("Address Line 1"), "text", { autocomplete: prefix + " address-line1" }));
		$box.append(field(prefix + "_line2", __("Address Line 2"), "text", { autocomplete: prefix + " address-line2" }));
		$box.append(field(prefix + "_city", __("City/Town"), "text", { autocomplete: prefix + " address-level2" }));
		$box.append(stateField(prefix));
		$box.append(field(prefix + "_pincode", __("Postal Code"), "text", { autocomplete: prefix + " postal-code" }));
		const $country = $("<select class='form-control' name='" + prefix + "_country'></select>");
		countries.forEach((name) => $("<option></option>").val(name).text(name).appendTo($country));
		if (country) $country.val(country);
		$("<div class='form-group mb-2'></div>")
			.append($("<label class='small mb-1'></label>").text(__("Country")))
			.append($country)
			.appendTo($box);

		const state = hub_erp.state_select.attach($box.find("[name='" + prefix + "_state']"), $country);
		suggestAddresses($box, prefix, state);
		return $box;
	}

	// Address Line 1 gets the shared address suggestions (address_autocomplete.js); a pick fills this group's boxes, which have
	// the Address field names after the group's prefix. A country the list does not offer is left as it is. The state is the code.
	const GUEST_NAMES = { address_line1: "line1", city: "city", state: "state", pincode: "pincode", country: "country" };

	function suggestAddresses($box, prefix, state) {
		const suggestions = window.hub_erp && hub_erp.address_autocomplete;
		if (!suggestions) return;

		const $field = (fieldname) => $box.find("[name='" + prefix + "_" + GUEST_NAMES[fieldname] + "']");
		suggestions.attach($field("address_line1").get(0), {
			has: (fieldname) => fieldname in GUEST_NAMES,
			set: (fieldname, value) => {
				// The state waits for its country's list (state_select.js); a country change reads that list.
				if (fieldname === "state") return state.set(value);

				const $input = $field(fieldname);
				if ($input.is("select") && !$input.find("option").filter((_i, option) => option.value === value).length) return;
				$input.val(value);
				if (fieldname === "country") $input.trigger("change");
			},
		});
	}

	function readPlace($card, prefix) {
		const value = (key) => ($card.find("[name='" + prefix + "_" + key + "']").val() || "").trim();
		return {
			line1: value("line1"),
			line2: value("line2"),
			city: value("city"),
			state: value("state"),
			pincode: value("pincode"),
			country: value("country"),
		};
	}

	function detailsCard(form) {
		const $card = $("<div class='frappe-card p-5 mb-3 hub-guest-details'></div>");
		$card.append($("<h6></h6>").text(__("Your details")));
		$card.append(field("email", __("Email"), "email", { autocomplete: "email", required: true }));
		$card.append(field("full_name", __("Full Name"), "text", { autocomplete: "name", required: true }));
		$card.append(field("phone", __("Phone"), "tel", { autocomplete: "tel", required: true }));
		$card.append(field("company_name", __("Company (optional)"), "text", { autocomplete: "organization" }));
		$card.append($("<h6 class='mt-3'></h6>").text(__("Shipping Address")));
		$card.append(placeFields("shipping", form.countries, form.country));
		const $same = $("<input type='checkbox' name='billing_same' checked class='mr-2' />");
		$card.append(
			$("<div class='checkbox my-2'></div>").append(
				$("<label class='font-md'></label>").append($same).append(
					document.createTextNode(__("Billing Address is same as Shipping Address"))
				)
			)
		);
		const $billing = $("<div class='d-none'></div>")
			.append($("<h6></h6>").text(__("Billing Address")))
			.append(placeFields("billing", form.countries, form.country));
		$card.append($billing);
		$same.on("change", () => $billing.toggleClass("d-none", $same.is(":checked")));
		if (form.email) $card.find("[name='email']").val(form.email);
		const $error = $("<div class='alert alert-danger d-none' role='alert'></div>");
		const $save = $("<button type='button' class='btn btn-primary w-100'></button>").text(__("Continue"));
		$card.append($error, $save);
		$save.on("click", () => {
			const text = (key) => ($card.find("[name='" + key + "']").val() || "").trim();
			const details = {
				email: text("email"),
				full_name: text("full_name"),
				phone: text("phone"),
				company_name: text("company_name"),
				shipping: readPlace($card, "shipping"),
				billing_same: $same.is(":checked") ? 1 : 0,
				billing: readPlace($card, "billing"),
			};
			$error.addClass("d-none");
			// A refusal shows in the card, not in a dialog.
			hub_erp.data
				.act(
					API + "details.save_details",
					{ details: JSON.stringify(details) },
					{ clears: ["Customer", "Address", "Contact"], btn: $save, silent: true }
				)
				.then(
					() => window.location.reload(),
					(error) => $error.html(hub_erp.data.serverReason(error?.answer) || __("Something went wrong!")).removeClass("d-none")
				);
		});
		return $card;
	}

	// Webshop's "Place Order" opens the order page. A shopper pays in the same session: straight to the Pay step.
	function patchPlaceOrder(form) {
		const shopping_cart = cart();
		shopping_cart.place_order = function (btn) {
			shopping_cart.freeze();
			// A refusal shows over the cart, not in a dialog.
			return hub_erp.data
				.act("webshop.webshop.shopping_cart.cart.place_order", {}, { clears: ["Sales Order", "Quotation"], btn, silent: true })
				.then(
					(name) => {
						$(btn).hide();
						const order = encodeURIComponent(name);
						window.location.href = form.checkout
							? `${PAY}?dn=${order}&dt=Sales%20Order&submit_doc=1&order_type=Shopping%20Cart`
							: `/orders/${order}`;
					},
					(error) => {
						shopping_cart.unfreeze();
						$("#cart-error")
							.empty()
							.html(hub_erp.data.serverReason(error?.answer) || __("Something went wrong!"))
							.toggle(true);
					}
				);
		};
	}

	function setupCart() {
		const $right = $(".cart-payment-addresses");
		if (!isShopper() || window.location.pathname !== "/cart" || !$right.length) return;
		// Until the details are saved, Webshop's address pickers and the button are hidden (CSS below).
		document.body.classList.add(HIDING);
		hub_erp.data.read("Customer", API + "details.get_form", {}, { type: "GET" }).then((form) => {
			if (!form) return;
			patchPlaceOrder(form);
			if (!form.ready) {
				$right.prepend(detailsCard(form));
				return;
			}
			document.body.classList.remove(HIDING);
			const $note = $("<div class='small text-muted mb-2'></div>").text(
				__("Order for {0}", [form.email]) + " · "
			);
			$("<a role='button'></a>")
				.text(__("Change"))
				.on("click", () => {
					$note.remove();
					document.body.classList.add(HIDING);
					$right.prepend(detailsCard(form));
				})
				.appendTo($note);
			$right.prepend($note);
		});
	}

	// ---- /orders/<name> ---------------------------------------------------------------------------------

	function setupOrder() {
		const match = /^\/orders\/([^/]+)$/.exec(window.location.pathname);
		if (!isShopper() || !match) return;
		hub_erp.data
			.read("Sales Order", API + "order_link.get_order_link", { order: decodeURIComponent(match[1]) }, { type: "GET" })
			.then((link) => {
				if (!link) return;
				const $notice = $("<div class='alert alert-info'></div>");
				$("<p class='mb-2'></p>")
					.text(
						__(
							"To see this order later, or to pay it again if a payment fails, keep this link. It needs no password, so keep it private. We also sent it to your email."
						)
					)
					.appendTo($notice);
				$("<input class='form-control' readonly />")
					.val(link)
					.on("focus", function () {
						this.select();
					})
					.appendTo($notice);
				$(".page_content").first().prepend($notice);
			});
	}

	const style = document.createElement("style");
	style.textContent =
		`body.${HIDING} [data-section], body.${HIDING} .checkbox:has(#input_same_billing), ` +
		`body.${HIDING} .btn-place-order { display: none !important; }`;
	document.head.appendChild(style);

	frappe.ready(() => {
		patchUpdateCart();
		replayPendingAdd();
		setupCart();
		setupOrder();
	});
})();
