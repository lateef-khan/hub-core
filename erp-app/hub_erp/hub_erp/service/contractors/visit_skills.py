# License: MIT
"""The skills a visit (Task) needs, and the skills of the contractors, read from the site.

A new visit, or one whose model changes, gets its model's skills in its Required Skills (Task `validate`), with the
importance of Support Settings. A skill a person took out stays out until the model changes again.
"""

import frappe

from hub_erp.service.contractors import settings, skills

SKILL = "Service Skill"
SUPPLIER = "Supplier"


def add_model_skills(doc, method=None) -> None:
	"""Task `validate`: a new visit, or one whose model changed, needs the skills of its model."""
	if not doc.get("item_code") or not (doc.is_new() or doc.has_value_changed("item_code")):
		return
	have = [(row.skill, row.importance) for row in doc.get("required_skills") or []]
	merged = skills.merge(have, model_skills_of(doc.item_code), settings.model_skill_importance())
	for skill, importance in merged[len(have) :]:
		doc.append("required_skills", {"skill": skill, "importance": importance})


def model_skills_of(item_code: str | None) -> list[str]:
	"""The skills of the model: of the Item itself, then of the template it is a variant of."""
	if not item_code:
		return []
	template = frappe.db.get_value("Item", item_code, "variant_of")
	models = [model for model in (item_code, template) if model]
	skill_models = {
		row.name: row.item_code
		for row in frappe.get_all(SKILL, filters={"item_code": ["in", models]}, fields=["name", "item_code"])
	}
	return skills.model_skills(skill_models, item_code, template)


def required_of(task: str) -> list[tuple[str, str]]:
	"""The `(skill, importance)` rows of the visit."""
	return [
		(row.skill, row.importance)
		for row in frappe.get_all(
			"Required Skill",
			filters={"parenttype": "Task", "parentfield": "required_skills", "parent": task},
			fields=["skill", "importance"],
			order_by="idx asc",
		)
		if row.skill
	]
