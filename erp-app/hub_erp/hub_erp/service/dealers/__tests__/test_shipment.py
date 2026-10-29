# License: MIT

from datetime import date

from hub_erp.service.dealers import shipment as module

SHIPPED = date(2026, 3, 2)


def test_a_unit_with_no_dealer_and_no_ship_day_gets_both():
	assert module.fields_to_fill({}, "Fitness Outlet", SHIPPED) == {
		"dealer": "Fitness Outlet",
		"shipped_on": SHIPPED,
	}


def test_a_unit_keeps_the_dealer_and_ship_day_it_has():
	current = {"dealer": "First Dealer", "shipped_on": date(2026, 1, 5)}
	assert module.fields_to_fill(current, "Fitness Outlet", SHIPPED) == {}


def test_a_unit_with_a_dealer_but_no_ship_day_gets_the_ship_day_only():
	assert module.fields_to_fill({"dealer": "First Dealer"}, "Fitness Outlet", SHIPPED) == {
		"shipped_on": SHIPPED
	}


def test_a_document_that_moved_no_stock_writes_no_ship_day():
	assert module.fields_to_fill({}, "Fitness Outlet", None) == {"dealer": "Fitness Outlet"}


def test_a_day_bought_before_the_ship_day_is_before_it():
	assert module.bought_before_shipped(date(2026, 3, 1), SHIPPED)


def test_the_day_it_shipped_is_not_before_it():
	assert not module.bought_before_shipped(SHIPPED, SHIPPED)


def test_a_day_after_the_ship_day_is_not_before_it():
	assert not module.bought_before_shipped(date(2026, 3, 3), SHIPPED)


def test_a_unit_with_no_ship_day_was_never_bought_before_it():
	assert not module.bought_before_shipped(date(2026, 3, 1), None)


def test_a_cancelled_delivery_clears_the_dealer_and_ship_day_of_a_unit_that_names_its_dealer():
	current = {"dealer": "Fitness Outlet", "shipped_on": SHIPPED}
	assert module.fields_to_clear(current, "Fitness Outlet") == {"dealer": None, "shipped_on": None}


def test_a_cancelled_delivery_keeps_a_unit_that_names_another_dealer():
	current = {"dealer": "Second Dealer", "shipped_on": SHIPPED}
	assert module.fields_to_clear(current, "Fitness Outlet") == {}
