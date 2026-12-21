from typing import Annotated

from pydantic import StringConstraints

# A restaurant or dish id from a client, such as "R001" or "D0001".
CatalogId = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{1,50}$")]
