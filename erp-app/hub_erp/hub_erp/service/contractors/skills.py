# License: MIT
"""What skills a job needs, and how well a contractor's skills fit them.

A skill (DocType Service Skill) is the company's: a model a contractor is certified to repair is one kind, a trade is
another. A contractor has skills (Supplier `contractor_skills`). A job needs skills, each a must-have or a nice-to-have
(the visit's `required_skills`). A skill with a Model is a model skill: a visit of that model, or of a variant of that
template, needs it.

No framework here, so the rules can be tested without a site.
"""

from dataclasses import dataclass, field

MUST = "Must have"
NICE = "Nice to have"
IMPORTANCES = (MUST, NICE)


@dataclass(frozen=True)
class SkillFit:
	"""How a contractor's skills fit a job: the must-haves it lacks, and the nice-to-haves it has."""

	missing: list[str] = field(default_factory=list)
	nice: list[str] = field(default_factory=list)

	@property
	def has_must(self) -> bool:
		return not self.missing


def model_skills(
	skill_models: dict[str, str], item_code: str | None, template: str | None = None
) -> list[str]:
	"""The skills of the model: those of the Item itself, then those of the template it is a variant of.
	`skill_models` is `{skill: model}` for each model skill."""
	models = [model for model in (item_code, template) if model]
	return [skill for model in models for skill, of in skill_models.items() if of == model]


def merge(required: list[tuple[str, str]], added: list[str], importance: str) -> list[tuple[str, str]]:
	"""`required` with each skill of `added` that it lacks, at `importance`. A skill already required keeps its own."""
	have = {skill for skill, _ in required}
	merged = list(required)
	for skill in added:
		if skill and skill not in have:
			merged.append((skill, importance))
			have.add(skill)
	return merged


def fit(skills: list[str], required: list[tuple[str, str]]) -> SkillFit:
	"""How the contractor's `skills` fit the job's `required` `(skill, importance)` rows."""
	owned = set(skills)
	return SkillFit(
		missing=[skill for skill, importance in required if importance != NICE and skill not in owned],
		nice=[skill for skill, importance in required if importance == NICE and skill in owned],
	)
