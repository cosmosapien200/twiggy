from typing import Annotated

from pydantic import Field

# An id from a client, limited to what the database column can hold.
RowId = Annotated[int, Field(gt=0, le=2_147_483_647)]
