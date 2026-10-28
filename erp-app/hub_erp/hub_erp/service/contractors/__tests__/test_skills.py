# License: MIT

from hub_erp.service.contractors import skills as module

MUST, NICE = module.MUST, module.NICE

# The skills of the design: one skill per model, and a trade.
SKILL_MODELS = {"T85 certified": "T85", "T85 Black certified": "T85-BLK", "E35 certified": "E35"}


def test_a_model_needs_its_own_skills_then_those_of_its_template():
	assert module.model_skills(SKILL_MODELS, "T85-BLK", "T85") == ["T85 Black certified", "T85 certified"]
	assert module.model_skills(SKILL_MODELS, "T85") == ["T85 certified"]
	assert module.model_skills(SKILL_MODELS, "F80") == []
	assert module.model_skills(SKILL_MODELS, "", None) == []


def test_a_skill_already_required_keeps_its_importance_and_is_not_added_twice():
	required = [("T85 certified", MUST)]
	assert module.merge(required, ["T85 certified", "Electrical", "Electrical", ""], NICE) == [
		("T85 certified", MUST),
		("Electrical", NICE),
	]


def test_a_contractor_lacks_the_must_haves_it_does_not_have_and_counts_the_nice_to_haves_it_has():
	required = [("T85 certified", MUST), ("Electrical", MUST), ("Same rate", NICE), ("Spanish", NICE)]
	found = module.fit(["Electrical", "Spanish", "Welding"], required)
	assert (found.missing, found.nice, found.has_must) == (["T85 certified"], ["Spanish"], False)
	assert module.fit(["T85 certified", "Electrical"], required).has_must


def test_a_job_that_needs_no_skill_fits_every_contractor():
	found = module.fit([], [])
	assert (found.missing, found.nice, found.has_must) == ([], [], True)
