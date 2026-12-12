class FolderProblems(Exception):
	"""A company's intent router folder or its models cannot be read. Each problem is one line."""

	def __init__(self, problems: list[str]) -> None:
		super().__init__("; ".join(problems))
		self.problems = problems
