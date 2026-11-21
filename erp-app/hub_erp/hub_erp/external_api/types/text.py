# License: MIT

from typing import Annotated

from pydantic import BeforeValidator

# A text field an outside service may send as null or leave out: read as "".
Text = Annotated[str, BeforeValidator(lambda value: "" if value is None else value)]
