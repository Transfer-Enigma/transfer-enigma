from pydantic import BaseModel, ConfigDict


class ContainerCatalogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    size: int
    type: str  # noqa: A003
    designation: str
    max_weight: float
