from pydantic import BaseModel, ConfigDict, Field


class CachePolicyPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    enabled: bool | None = None
    ttl: int | None = Field(default=None, ge=1)
