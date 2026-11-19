# License: MIT

from typing import Annotated, Any

from pydantic import BeforeValidator

from hub_erp.geolocation.types.locationiq_place import LocationIQPlace


def one_is_a_list(answer: Any) -> Any:
	# The docs' examples of autocomplete and lookup show one place on its own, not in a list.
	return [answer] if isinstance(answer, dict) else answer


# The places of a LocationIQ answer: a list of them, or one place on its own.
LocationIQPlaces = Annotated[list[LocationIQPlace], BeforeValidator(one_is_a_list)]
