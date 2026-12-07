"""Shared conventions for API responses.

Every response model derives from ``ApiModel``: immutable, strict about unknown fields. Aware
datetimes serialise as ISO 8601 with their offset. Each route module defines its own models next
to its routes; the ones shared by several areas live here.
"""

from claudechestra.models import ModuleStatus
from pydantic import BaseModel, ConfigDict


class ApiModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class CurrentRunOut(ApiModel):
    run_id: str
    task_id: str
    step: int
    """1-based step now running; 0 before the first step starts."""
    steps: int
    elapsed_s: float
    timeout_s: int


class ModulesOut(ApiModel):
    modules: list[ModuleStatus]
