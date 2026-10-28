# License: MIT

from hub_erp.service.contractors import assignment_rule as module
from hub_erp.service.contractors.ranking import RankingSteps

JOB = module.Job(
	brand="Brand A",
	item_groups=("Treadmills", "Products", "All Item Groups"),
	territories=("Austin", "Texas", "All Territories"),
	dealer="Fitness Outlet",
)


def test_a_blank_condition_holds_for_every_job_and_a_set_one_must_match():
	assert module.applies(module.Rule("Any"), JOB)
	assert module.applies(
		module.Rule("Brand", brand="Brand A", item_group="Products", territory="Texas"), JOB
	)
	assert not module.applies(module.Rule("Other brand", brand="Brand B"), JOB)
	assert not module.applies(module.Rule("Bikes", item_group="Bikes"), JOB)
	assert not module.applies(module.Rule("Ohio", territory="Ohio"), JOB)
	assert module.applies(module.Rule("Dealer", needs_dealer=True), JOB)
	assert not module.applies(module.Rule("Dealer", needs_dealer=True), module.Job(brand="Brand A"))


def test_the_job_takes_the_matching_rule_of_the_highest_priority_then_by_name():
	rules = [
		module.Rule("Everything", priority=0),
		module.Rule("B brand", priority=10, brand="Brand B"),
		module.Rule("Texas", priority=5, territory="Texas"),
		module.Rule("A Texas twin", priority=5, territory="Texas"),
	]
	assert module.choose(rules, JOB).name == "A Texas twin"
	assert module.choose(rules, module.Job(brand="Brand B")).name == "B brand"
	assert module.choose(rules[1:], module.Job()) is None


def offerable(name="C", preferred=None, skills=(), email="jobs@c.example.com"):
	return {"supplier": name, "preferred": preferred, "skill_names": list(skills), "job_email": email}


# The plan's example of which jobs are offered by themselves: a dealer's preferred contractor, or another contractor
# with a given skill.
def test_the_rule_offers_by_itself_to_a_preferred_contractor_or_one_with_its_skill():
	rule = module.Rule(
		"Auto", auto_assign=True, offer_preferred=True, offer_others=True, offer_skill="Same rate"
	)
	assert module.may_offer(rule, offerable(preferred=1))
	assert module.may_offer(rule, offerable(skills=("Same rate",)))
	assert not module.may_offer(rule, offerable(skills=("Other",)))
	assert not module.may_offer(rule, offerable(preferred=1, email=""))


def test_a_rule_can_offer_only_to_preferred_contractors_or_only_to_others():
	only_preferred = module.Rule("Preferred", offer_preferred=True, offer_others=False)
	assert module.may_offer(only_preferred, offerable(preferred=2))
	assert not module.may_offer(only_preferred, offerable())
	only_others = module.Rule("Others", offer_preferred=False, offer_others=True)
	assert not module.may_offer(only_others, offerable(preferred=1))
	assert module.may_offer(only_others, offerable())


def test_with_the_preferred_step_off_a_preferred_contractor_counts_as_any_other():
	rule = module.Rule(
		"No preferred", steps=RankingSteps(use_preferred=False), offer_preferred=True, offer_others=False
	)
	assert not module.may_offer(rule, offerable(preferred=1))
