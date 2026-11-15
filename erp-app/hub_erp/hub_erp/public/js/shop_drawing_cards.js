// License: MIT
// The drawing cards above the shop's product list (shop_finished_good_filter.js draws them): one card for each picked finished good that
// has a drawing the shop shows (exploded_view/shop.py `shop_drawings`), each a link to the finished good's drawing page. One
// card is a card. Two or more are a carousel: one card at a time in a row that scrolls sideways (a swipe on a phone, the
// ‹ › buttons and the dots anywhere). The first time in a visit the row becomes a carousel it scrolls half a card to the
// left, stops a moment and comes back, once, to show there is more; not when the browser asks for reduced motion.
// `hub_erp.shop.drawing_cards`: `create(options)`, and the plain functions the tests read.
(function () {
	frappe.provide("hub_erp.shop");

	const SEEN = "hub_erp_drawing_carousel_shown";
	// The hint: out to half a card, easing off; a short stop; back, easing in and out. Times in ms.
	const NUDGE = { share: 0.5, out: 450, hold: 200, back: 550 };
	const NUDGE_MS = NUDGE.out + NUDGE.hold + NUDGE.back;
	const easeOutCubic = (p) => 1 - (1 - p) ** 3;
	const easeInOutCubic = (p) => (p < 0.5 ? 4 * p ** 3 : 1 - (-2 * p + 2) ** 3 / 2);

	/** "none", "single" or "carousel", for this many cards. */
	function layout(count) {
		if (count >= 2) return "carousel";
		return count === 1 ? "single" : "none";
	}

	/** Whether to play the hint: the row has just become a carousel, it has not played in this visit, and motion is fine. */
	function shouldNudge({ was, now, seen, reducedMotion }) {
		return now === "carousel" && was !== "carousel" && !seen && !reducedMotion;
	}

	/** How far left the row is `elapsed` ms into the hint: out to `distance`, a stop, and back (NUDGE). */
	function nudgeOffset(elapsed, distance) {
		const { out, hold, back } = NUDGE;
		if (elapsed <= 0 || elapsed >= NUDGE_MS) return 0;
		if (elapsed < out) return distance * easeOutCubic(elapsed / out);
		if (elapsed < out + hold) return distance;
		return distance * (1 - easeInOutCubic((elapsed - out - hold) / back));
	}

	/** The card a row scrolled to `scrollLeft` shows, for cards `step` pixels apart. */
	function cardAt(scrollLeft, step, count) {
		if (!step || count < 1) return 0;
		return Math.min(count - 1, Math.max(0, Math.round(scrollLeft / step)));
	}

	/**
	 * `options`: `fetch(codes)`, a promise of the cards (`shop_drawings`); `storage` (sessionStorage); `reducedMotion()`;
	 * `translate(text, values)`; `escape(text)`. Returns `{node, show(codes)}`: `node` is the holder to put above the list,
	 * `show` draws the cards of the picked finished good codes (none: nothing).
	 */
	function create(options) {
		const t = options.translate || ((text, values) => (values || []).reduce((out, value, n) => out.replace(`{${n}}`, value), text));
		const escape = options.escape || ((text) => String(text ?? ""));
		const node = document.createElement("section");
		node.className = "drawing-cards hidden";
		node.setAttribute("aria-label", t("Parts diagrams"));
		let shown = null;
		let ticket = 0;
		let was = "none";
		let stop = null;

		function cardHtml(card, index, count) {
			const turn = Number(card.turn) || 0;
			const sideways = turn % 180 ? " dc-sideways" : "";
			const picture = card.image
				? `<span class="dc-picture${sideways}"><img src="${escape(card.image)}" alt="" loading="lazy" style="--dc-turn: ${turn}deg"></span>`
				: `<span class="dc-picture dc-blank" aria-hidden="true"></span>`;
			const label = count > 1 ? ` aria-label="${escape(t("{0} of {1}: parts diagram of {2}", [index + 1, count, card.finished_good_name]))}"` : "";
			return `<a class="dc-card" href="${escape(card.url)}"${label}>
					${picture}
					<span class="dc-text">
						<span class="dc-eyebrow">${escape(t("Parts diagram"))}</span>
						<span class="dc-name">${escape(card.finished_good_name)}</span>
						<span class="dc-title">${escape(card.title)}</span>
						<span class="dc-open">${escape(t("Open the drawing"))} &rsaquo;</span>
					</span>
				</a>`;
		}

		function draw(cards) {
			stop?.();
			const now = layout(cards.length);
			node.classList.toggle("hidden", now === "none");
			node.classList.toggle("dc-carousel", now === "carousel");
			node.innerHTML = "";
			if (now === "none") {
				was = now;
				return;
			}
			const track = document.createElement("div");
			track.className = "dc-track";
			track.innerHTML = cards.map((card, index) => cardHtml(card, index, cards.length)).join("");
			node.append(track);
			if (now === "carousel") carousel(track, cards.length);
			const nudge = shouldNudge({ was, now, seen: Boolean(options.storage?.getItem(SEEN)), reducedMotion: options.reducedMotion?.() });
			was = now;
			if (nudge) requestAnimationFrame(() => requestAnimationFrame(() => hint(track)));
		}

		function carousel(track, count) {
			track.setAttribute("tabindex", "0");
			const controls = document.createElement("div");
			controls.className = "dc-controls";
			controls.innerHTML = `<button type="button" class="dc-prev" aria-label="${escape(t("Previous drawing"))}">&lsaquo;</button>
				<span class="dc-dots">${Array.from(
					{ length: count },
					(_, n) => `<button type="button" class="dc-dot" data-index="${n}" aria-label="${escape(t("Drawing {0} of {1}", [n + 1, count]))}"></button>`
				).join("")}</span>
				<button type="button" class="dc-next" aria-label="${escape(t("Next drawing"))}">&rsaquo;</button>`;
			node.append(controls);
			const step = () => {
				const cards = track.children;
				return cards.length > 1 ? cards[1].offsetLeft - cards[0].offsetLeft : track.clientWidth;
			};
			const smooth = () => (options.reducedMotion?.() ? "auto" : "smooth");
			const go = (index) => track.scrollTo({ left: Math.max(0, Math.min(count - 1, index)) * step(), behavior: smooth() });
			const paint = () => {
				const at = cardAt(track.scrollLeft, step(), count);
				controls.querySelectorAll(".dc-dot").forEach((dot, n) => dot.setAttribute("aria-current", String(n === at)));
				controls.querySelector(".dc-prev").disabled = at === 0;
				controls.querySelector(".dc-next").disabled = at === count - 1;
			};
			let frame = 0;
			track.addEventListener("scroll", () => {
				cancelAnimationFrame(frame);
				frame = requestAnimationFrame(paint);
			});
			controls.addEventListener("click", (event) => {
				const button = event.target.closest("button");
				if (!button) return;
				const at = cardAt(track.scrollLeft, step(), count);
				if (button.classList.contains("dc-prev")) go(at - 1);
				else if (button.classList.contains("dc-next")) go(at + 1);
				else go(Number(button.dataset.index));
			});
			track.addEventListener("keydown", (event) => {
				if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
				event.preventDefault();
				go(cardAt(track.scrollLeft, step(), count) + (event.key === "ArrowRight" ? 1 : -1));
			});
			paint();
		}

		// Half a card to the left, a stop, and back. Snapping is off while it plays, and a touch or a click stops it.
		function hint(track) {
			const card = track.firstElementChild;
			if (!node.isConnected || !card?.offsetWidth) return;
			options.storage?.setItem(SEEN, "1");
			const from = track.scrollLeft;
			const distance = card.offsetWidth * NUDGE.share;
			const start = performance.now();
			let frame = 0;
			track.classList.add("dc-nudging");
			const end = () => {
				cancelAnimationFrame(frame);
				track.scrollLeft = from;
				track.classList.remove("dc-nudging");
				track.removeEventListener("pointerdown", end);
				stop = null;
			};
			const tick = (time) => {
				const elapsed = time - start;
				if (elapsed >= NUDGE_MS) return end();
				track.scrollLeft = from + nudgeOffset(elapsed, distance);
				frame = requestAnimationFrame(tick);
			};
			track.addEventListener("pointerdown", end);
			stop = end;
			frame = requestAnimationFrame(tick);
		}

		function show(codes) {
			const key = JSON.stringify(codes);
			if (key === shown) return Promise.resolve();
			shown = key;
			const mine = ++ticket;
			if (!codes.length) {
				draw([]);
				return Promise.resolve();
			}
			return Promise.resolve(options.fetch(codes)).then(
				(cards) => mine === ticket && draw(cards || []),
				() => mine === ticket && draw([])
			);
		}

		return { node, show };
	}

	hub_erp.shop.drawing_cards = { create, layout, shouldNudge, nudgeOffset, cardAt, SEEN, NUDGE_MS };
})();
