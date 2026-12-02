# License: MIT

import sys
import types
from unittest import mock

import pytest

from hub_erp.search import engine
from hub_erp.search.__tests__.fake_site import FakeSite
from hub_erp.shop import found_parts
from hub_erp.shop import listing as module

GROUP = "Spirit Warehouse - SM"
LEAF = "Stores - SM"
PRICE_LIST = "Retail - Spirit"
PARTY = object()


class Dict(dict):
	"""A row as the framework gives it: its fields read and set as attributes too."""

	__getattr__ = dict.get
	__setattr__ = dict.__setitem__


class ProductQuery:
	"""Webshop's `ProductQuery` (product_data_engine/query.py), with what the subclass uses of it."""

	def __init__(self):
		self.settings = Dict(show_stock_availability=1)
		self.page_length = 24
		self.filter_with_discount = False
		self.filters = [["published", "=", 1]]
		self.or_filters = [["item_code", "like", "%belt%"], ["item_name", "like", "%belt%"]]
		self.fields = ["web_item_name", "name", "item_code", "website_warehouse", "ranking", "on_backorder"]

	def get_price_discount_info(self, item, price_object, discount_list):
		item.formatted_price = price_object["formatted_price"]
		if price_object.get("discount_percent"):
			discount_list.append(price_object["discount_percent"])


def part(code, warehouse=GROUP, on_backorder=0):
	return Dict(item_code=code, website_warehouse=warehouse, on_backorder=on_backorder)


@pytest.fixture
def site():
	"""Webshop's product info and query modules with stand-ins that keep their calls. The cart is on and shows prices to
	a visitor who is not signed in. GROUP is a group warehouse (lft 10, rgt 4089), LEAF is not. Every part is a stock
	item with no stock, no price and no wishlist row, unless a test says otherwise."""
	calls = types.SimpleNamespace(price_list=[], party=0, price=[], bundle=[])
	state = types.SimpleNamespace(
		settings=Dict(
			enabled=1,
			show_price=1,
			hide_price_for_guest=0,
			default_customer_group="Individual",
			company="Spirit Manufacturing",
		),
		prices={},
		stock_items=None,
		stock={},
		wished=[],
	)

	def set_price_list(settings, quotation):
		calls.price_list.append((settings, quotation))
		return PRICE_LIST

	def get_party(user=None):
		calls.party += 1
		return PARTY

	def get_price(item_code, price_list, customer_group, company, qty=1, party=None):
		calls.price.append((item_code, price_list, customer_group, company, party))
		return state.prices.get(item_code)

	def get_non_stock_item_status(item_code, item_warehouse_field):
		calls.bundle.append((item_code, item_warehouse_field))
		return 1

	product_info = types.ModuleType("webshop.webshop.shopping_cart.product_info")
	product_info.get_shopping_cart_settings = lambda: state.settings
	product_info._set_price_list = set_price_list
	product_info.get_party = get_party
	product_info.get_price = get_price
	query = types.ModuleType("webshop.webshop.product_data_engine.query")
	query.get_non_stock_item_status = get_non_stock_item_status
	modules = {module.PRODUCT_INFO_MODULE: product_info, module.QUERY_MODULE: query}

	def get_all(doctype, filters=None, pluck=None, **kwargs):
		codes = filters["item_code" if doctype == "Wishlist Item" else "name"][1]
		if doctype == "Item":
			stock_items = state.stock_items if state.stock_items is not None else codes
			return [code for code in codes if code in stock_items]
		assert doctype == "Wishlist Item"
		return [code for code in codes if code in state.wished]

	def sql(query, values):
		warehouse = GROUP if "lft" in values else values["warehouse"]
		return [
			(code, state.stock[(code, warehouse)])
			for code in values["item_codes"]
			if (code, warehouse) in state.stock
		]

	with (
		mock.patch.dict(sys.modules, modules),
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(
			module, "group_bounds", lambda warehouse: (10, 4089) if warehouse == GROUP else None
		),
	):
		frappe.session.user = "Guest"
		frappe.get_all.side_effect = get_all
		frappe.db.sql.side_effect = sql
		yield types.SimpleNamespace(
			calls=calls, state=state, frappe=frappe, engine=module.wrap(ProductQuery)()
		)


def display(site, items, cart_items=()):
	discounts = []
	result, discounts = site.engine.add_display_details(items, discounts, list(cart_items))
	return result, discounts


# The count


@pytest.fixture
def database():
	"""The database: the listing query with run=False is a query object, and `count(*)` over it is 9,035."""
	listing = object()
	page = [Dict(item_code="P-1")]
	with mock.patch.object(module, "frappe") as frappe:
		frappe.db.get_all.side_effect = lambda doctype, run=True, **kwargs: page if run else listing
		frappe.qb.from_.return_value.select.return_value.run.return_value = [(9035,)]
		yield types.SimpleNamespace(frappe=frappe, listing=listing, page=page)


def test_the_count_is_the_databases_count_over_webshops_own_listing_query(database):
	"""Webshop reads the name of every part from the start to the end and counts them: 9,083 rows for page one."""
	engine = module.wrap(ProductQuery)()

	items, count = engine.query_items(start=48)

	assert (items, count) == (database.page, 9035)
	database.frappe.qb.from_.assert_called_once_with(database.listing)
	counted, page = database.frappe.db.get_all.call_args_list
	assert counted == mock.call(
		"Website Item",
		filters=[["published", "=", 1]],
		or_filters=[["item_code", "like", "%belt%"], ["item_name", "like", "%belt%"]],
		limit_page_length=184467440737095516,
		limit_start=48,
		order_by="ranking desc",
		run=False,
	)
	assert page == mock.call(
		"Website Item",
		fields=["web_item_name", "name", "item_code", "website_warehouse", "ranking", "on_backorder"],
		filters=[["published", "=", 1]],
		or_filters=[["item_code", "like", "%belt%"], ["item_name", "like", "%belt%"]],
		limit_page_length=24,
		limit_start=48,
		order_by="ranking desc",
	)


def test_a_discount_filter_still_reads_every_row_from_the_start_as_webshop_does(database):
	"""Webshop filters by discount after the query, so it reads every row and cuts the page itself."""
	engine = module.wrap(ProductQuery)()
	engine.filter_with_discount = True

	engine.query_items(start=0)

	assert database.frappe.db.get_all.call_args.kwargs["limit_page_length"] == 184467440737095516


# The price


def test_the_price_list_and_party_are_read_once_for_the_page_and_each_part_gets_erpnexts_price(site):
	site.state.prices = {"P-1": {"formatted_price": "$ 12.50"}, "P-3": {"formatted_price": "$ 4.00"}}

	result, _ = display(site, [part("P-1"), part("P-2"), part("P-3")])

	assert len(site.calls.price_list) == 1
	assert site.calls.party == 1
	assert site.calls.price == [
		("P-1", PRICE_LIST, "Individual", "Spirit Manufacturing", PARTY),
		("P-2", PRICE_LIST, "Individual", "Spirit Manufacturing", PARTY),
		("P-3", PRICE_LIST, "Individual", "Spirit Manufacturing", PARTY),
	]
	assert [item.get("formatted_price") for item in result] == ["$ 12.50", None, "$ 4.00"]


def test_a_discount_goes_into_the_discount_filter_as_webshop_does(site):
	site.state.prices = {"P-1": {"formatted_price": "$ 9.00", "discount_percent": 10}}

	_, discounts = display(site, [part("P-1")])

	assert discounts == [10]


@pytest.mark.parametrize(
	("settings", "user", "price_lists", "parties"),
	[
		pytest.param({"enabled": 0}, "Guest", 0, 0, id="cart off: Webshop reads nothing"),
		pytest.param({"show_price": 0}, "Guest", 1, 0, id="prices off: the price list only"),
		pytest.param({"hide_price_for_guest": 1}, "Guest", 1, 1, id="hidden from a visitor"),
	],
)
def test_no_price_where_webshop_shows_none(site, settings, user, price_lists, parties):
	site.state.settings.update(settings)
	site.state.prices = {"P-1": {"formatted_price": "$ 12.50"}}
	site.frappe.session.user = user

	result, _ = display(site, [part("P-1")])

	assert "formatted_price" not in result[0]
	assert site.calls.price == []
	assert (len(site.calls.price_list), site.calls.party) == (price_lists, parties)


def test_a_signed_in_customer_sees_the_price_that_is_hidden_from_a_visitor(site):
	site.state.settings.update(hide_price_for_guest=1)
	site.state.prices = {"P-1": {"formatted_price": "$ 12.50"}}
	site.frappe.session.user = "pat@example.com"

	result, _ = display(site, [part("P-1")])

	assert result[0].formatted_price == "$ 12.50"


def test_an_empty_page_asks_for_no_party(site):
	"""Webshop asks for the party once for each part, so a page with no part asks for none (`get_party` makes a Customer
	for a new user)."""
	assert display(site, []) == ([], [])
	assert (site.calls.price_list, site.calls.party) == ([], 0)
	site.frappe.get_all.assert_not_called()


# The "in stock" mark, the cart and the wishlist


def test_the_in_stock_mark_follows_webshops_rules(site):
	site.state.stock_items = {"BACK", "NO-WH", "G-IN", "G-OUT", "G-NEG", "G-NONE", "L-IN"}
	site.state.stock = {
		("BACK", GROUP): 5,
		("G-IN", GROUP): 3,
		("G-OUT", GROUP): 0,
		("G-NEG", GROUP): -2,
		("L-IN", LEAF): 1,
	}
	items = [
		part("BACK", on_backorder=1),
		part("BUNDLE", LEAF),
		part("SERVICE", None),
		part("NO-WH", None),
		part("G-IN"),
		part("G-OUT"),
		part("G-NEG"),
		part("G-NONE"),
		part("L-IN", LEAF),
	]

	result, _ = display(site, items)

	assert {item.item_code: item.in_stock for item in result} == {
		"BACK": False,  # on back order
		"BUNDLE": 1,  # not a stock item, with a warehouse: Webshop's answer for a product bundle
		"SERVICE": True,  # not a stock item, no warehouse
		"NO-WH": False,  # a stock item with no warehouse
		"G-IN": True,
		"G-OUT": False,
		"G-NEG": True,  # Webshop's mark is "the stock is not 0"
		"G-NONE": False,  # no Bin under the group
		"L-IN": True,
	}
	assert site.calls.bundle == [("BUNDLE", "website_warehouse")]


def test_the_bins_are_one_query_for_each_warehouse_over_the_group_tree_or_the_one_warehouse(site):
	display(site, [part("G-1"), part("L-1", LEAF), part("G-2")])

	group, leaf = (call.args[1] for call in site.frappe.db.sql.call_args_list)
	assert group == {"item_codes": ("G-1", "G-2"), "lft": 10, "rgt": 4089}
	assert leaf == {"item_codes": ("L-1",), "warehouse": LEAF}


def test_a_page_of_24_parts_in_one_warehouse_reads_its_items_bins_and_wishlist_in_3_queries(site):
	"""Webshop runs about 9 queries for each part besides its price: 216 for a page of 24."""
	display(site, [part(f"P-{n}") for n in range(24)])

	assert site.frappe.get_all.call_count + site.frappe.db.sql.call_count == 3
	site.frappe.db.get_value.assert_not_called()
	site.frappe.db.exists.assert_not_called()


def test_no_stock_is_read_when_the_shop_shows_none(site):
	site.engine.settings.show_stock_availability = 0

	result, _ = display(site, [part("G-1")])

	assert "in_stock" not in result[0]
	site.frappe.db.sql.assert_not_called()


def test_the_cart_and_wishlist_marks(site):
	site.state.wished = ["P-2"]

	result, _ = display(site, [part("P-1"), part("P-2")], cart_items=["P-1"])

	assert [(item.in_cart, item.wished) for item in result] == [(True, False), (False, True)]
	assert site.frappe.get_all.call_args_list[-1] == mock.call(
		"Wishlist Item", filters={"parent": "Guest", "item_code": ["in", ["P-1", "P-2"]]}, pluck="item_code"
	)


# install


@pytest.fixture
def api():
	webshop_api = types.ModuleType(module.API_MODULE)
	webshop_api.ProductQuery = ProductQuery
	with mock.patch.dict(sys.modules, {module.API_MODULE: webshop_api}):
		yield webshop_api


def test_after_install_webshops_listing_call_counts_in_the_database(api, database):
	module.install()

	assert api.ProductQuery().query_items(start=0) == (database.page, 9035)


def test_install_twice_wraps_once(api):
	module.install()
	installed = api.ProductQuery

	module.install()

	assert api.ProductQuery is installed


def test_install_does_nothing_on_a_bench_without_webshop():
	with mock.patch.object(module.importlib, "import_module", side_effect=ModuleNotFoundError):
		module.install()


# The search

ITEM_INDEX = "erpnext.stock.doctype.item.item_search.get_item_search_candidates"


def listed_parts(term, *, built=True, item_codes=None):
	"""The codes of the Website Items that Webshop's own read lists for a search of `term` (its `filters`, read by the framework),
	on a shop of three published parts, and an unpublished one, and with `item_codes` as the field filter on `item_code`
	that Webshop turns a picked finished good into."""
	site = FakeSite()
	for code, name in {"5512": "Belt", "A-5512": "Belt kit", "R-1": "Roller"}.items():
		site.add("Item", code, item_name=name)
		site.add("Website Item", f"WEB-{code}", item_code=code, published=1)
	site.add("Item", "B-5512", item_name="Belt guard")
	site.add("Website Item", "WEB-B-5512", item_code="B-5512", published=0)
	site.item_search_index(ITEM_INDEX, built=built)
	with site.serving(engine, found_parts):
		query = module.wrap(ProductQuery)()
		if item_codes:
			query.filters.append(["item_code", "in", item_codes])
		query.build_search_filters(term)
		filters = [["Website Item", *each] if isinstance(each, list) else each for each in query.filters]

		return [
			row["item_code"] for row in site.get_all("Website Item", filters=filters, fields=["item_code"])
		]


@pytest.mark.parametrize("built", [True, False])
def test_a_search_lists_the_published_parts_whose_item_the_item_rule_finds(built):
	assert listed_parts("5512", built=built) == ["5512", "A-5512"]
	assert listed_parts("elt k", built=built) == ["A-5512"]
	assert listed_parts("55", built=built) == []


@pytest.mark.parametrize("built", [True, False])
def test_a_search_with_a_finished_good_picked_lists_only_the_found_parts_that_fit_it(built):
	assert listed_parts("5512", built=built, item_codes=["A-5512", "R-1"]) == ["A-5512"]
	assert listed_parts("5512", built=built, item_codes=["R-1"]) == []
