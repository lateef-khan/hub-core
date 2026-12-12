"""The answer templates of acme/templates: a channel's file replaces the default only where it exists."""

from acme import FOLDER

from hub_agno.intent.templates import Templates

TEMPLATES = Templates(FOLDER / "templates")


def test_a_chat_gets_its_own_words_and_a_call_the_default() -> None:
	values = {"department": "service"}

	assert TEMPLATES.render("service_repair", "text", values) == (
		"I am passing this chat to our service team. They will reply here."
	)
	assert TEMPLATES.render("service_repair", "voice", values) == (
		"I will connect you with our service team now. I am passing on what you told me."
	)


def test_an_if_block_renders_on_one_line() -> None:
	assert TEMPLATES.render(
		"order_status", "voice", {"found": True, "case": "100200-1", "status": "open"}
	) == ("Your case 100200-1 is open.")


def test_the_files_and_values_of_a_template() -> None:
	assert TEMPLATES.files("did_you_mean") == ["did_you_mean.j2", "did_you_mean.text.j2"]
	assert TEMPLATES.variables("parts.j2") == {"found", "part", "part_no", "price", "phone"}
