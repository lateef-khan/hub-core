"""The agent's reply on a voice call: words for the caller, then maybe a last line `PLAN: ...` for the voice only.

The hub program's phone reads the same shape: only the reply's last non-empty line counts, and only when it starts
with the plain capital label `PLAN:`. A `PLAN:` line anywhere else is words.
"""

LABEL = "PLAN:"


def split_plan(reply: str) -> tuple[str, str | None]:
	"""Return the reply's words, and its plan when its last non-empty line is one."""
	lines = reply.rstrip().split("\n")

	if lines[-1].startswith(LABEL):
		plan = lines[-1].removeprefix(LABEL).strip()

		return "\n".join(lines[:-1]).rstrip(), plan or None

	return reply.rstrip(), None
