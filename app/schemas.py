from pydantic import BaseModel

class SourceCreate(BaseModel):
    name: str
    source_type: str
    url: str
    language: str = "uk"
    enabled: bool = True
    priority: int = 50
    notes: str | None = None

class SourceOut(SourceCreate):
    id: int
    model_config = {"from_attributes": True}
