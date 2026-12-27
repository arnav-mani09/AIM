from typing import Annotated

from pydantic import Field


StoredPlayerNumber = Annotated[int, Field(ge=-(2 ** 31), le=2 ** 31 - 1)]
