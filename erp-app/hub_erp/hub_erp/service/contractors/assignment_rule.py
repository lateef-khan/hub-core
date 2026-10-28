# License: MIT
"""Which Contractor Assignment Rule a job takes, and whether the rule may offer the job to a contractor by itself.

The rule has the shape of Frappe's Assignment Rule: what it applies to, a priority and an on/off switch. Its conditions
are fixed fields, not code: the brand of the job's model, the Item Group the model is in (or under), the territory the
job is in (or under), and whether the job has a dealer. A blank condition holds for every job. A job takes the enabled
rule of the highest priority whose conditions it meets; two of the same priority go by name.

No Frappe here, so the rules can be tested without a site.
"""

from dataclasses import dataclass, field

from hub_erp.service.contractors.ranking import DEFAULT_STEPS, RankingSteps

# What the rule does when a contractor does not reply in time.
NEXT_CONTRACTOR = "Next contractor"
A_PERSON = "A person"
AFTER_LIMITS = (NEXT_CONTRACTOR, A_PERSON)

# A company sets its own; these only keep a new rule from waiting forever or offering without end.
DEFAULT_REPLY_DAYS = 2.0
DEFAULT_MAX_OFFERS = 3


@dataclass(frozen=True)
class Rule:
	name: str
	priority: int = 0
	brand: str = ""
	item_group: str = ""
	territory: str = ""
	needs_dealer: bool = False
	steps: RankingSteps = DEFAULT_STEPS
	auto_assign: bool = False
	# Who the rule may offer a job to by itself: a dealer's preferred contractor, and the others, those only with
	# `offer_skill` when it is set.
	offer_preferred: bool = True
	offer_others: bool = True
	offer_skill: str = ""
	reply_days: float = DEFAULT_REPLY_DAYS
	after_limit: str = NEXT_CONTRACTOR
	max_offers: int = DEFAULT_MAX_OFFERS
	email_template: str = ""


@dataclass(frozen=True)
class Job:
	"""What a rule's conditions read of a job. `item_groups` and `territories` are the model's Item Group and the job's
	territory, each followed by every one above it."""

	brand: str = ""
	item_groups: tuple[str, ...] = field(default_factory=tuple)
	territories: tuple[str, ...] = field(default_factory=tuple)
	dealer: str = ""


def applies(rule: Rule, job: Job) -> bool:
	return (
		(not rule.brand or rule.brand == job.brand)
		and (not rule.item_group or rule.item_group in job.item_groups)
		and (not rule.territory or rule.territory in job.territories)
		and (not rule.needs_dealer or bool(job.dealer))
	)


def choose(rules: list[Rule], job: Job) -> Rule | None:
	"""The rule the job takes, of the enabled `rules`: the highest priority whose conditions it meets."""
	matching = sorted(
		(rule for rule in rules if applies(rule, job)), key=lambda rule: (-rule.priority, rule.name)
	)
	return matching[0] if matching else None


def may_offer(rule: Rule, row: dict) -> bool:
	"""Whether the rule may offer the job to the contractor of `row` by itself. It needs an Email for Job Requests."""
	if not row.get("job_email"):
		return False
	if row.get("preferred") is not None and rule.steps.use_preferred:
		return rule.offer_preferred
	return rule.offer_others and (not rule.offer_skill or rule.offer_skill in (row.get("skill_names") or []))
