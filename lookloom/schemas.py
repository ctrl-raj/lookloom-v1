from pydantic import BaseModel, Field


class ClothingItem(BaseModel):
    category: str = Field(description="The type of garment, such as shirt, jeans, or jacket.")
    color: str | None = Field(description="Visible color, or null if unclear.")
    pattern: str | None = Field(description="Visible pattern, or null if unclear.")
    description: str = Field(description="A concise description of visible garment details.")


class ClothingResult(BaseModel):
    items: list[ClothingItem] = Field(description="Visible clothing items; an empty list if none are visible.")
