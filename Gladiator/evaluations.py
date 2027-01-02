"""Request body for admin evaluation runs."""

from typing import Literal

from pydantic import BaseModel


class EvaluationRequest(BaseModel):
    kind: Literal["offline", "live", "expanded"] = "offline"
