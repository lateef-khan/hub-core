"""The fake model for an agent's tests (hub_agno.fake_model): each call gets the next answer, then the last one again
(agno-image/README.md, "hub_agno")."""

from agno.agent import Agent

from hub_agno import fake_model


def test_an_agent_on_the_fake_model_gets_its_answers_in_turn_then_the_last_one_again() -> None:
	with fake_model("Hello.", "Goodbye.") as model:
		agent = Agent(id="greeter", model=model)

		contents = [agent.run(text).content for text in ("Hi", "Bye", "Bye again")]

	assert contents == ["Hello.", "Goodbye.", "Goodbye."]
