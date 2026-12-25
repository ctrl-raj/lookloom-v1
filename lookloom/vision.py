import base64
import os

from openai import OpenAI

from lookloom.schemas import ClothingResult


INSTRUCTIONS = """Identify the clothing visible in the supplied outfit inspiration image.
Return one item per distinct visible garment, such as a shirt, trousers, dress, coat,
or skirt. Exclude shoes, bags, jewelry, hats, other accessories, and non-clothing.
Describe only visible details. Do not guess brands, exact materials, or obscured items.
Use null when color or pattern cannot be determined. If no clothes are visible,
return an empty items list. If an image has multiple people, include visible garments
without inventing unseen ones."""


class NoModelOutputError(Exception):
    """The model did not return a usable structured result."""


def identify_clothes(image: bytes, media_type: str) -> ClothingResult:
    client = OpenAI()
    encoded = base64.b64encode(image).decode("ascii")
    response = client.responses.parse(
        model=os.environ.get("OPENAI_MODEL", "gpt-6-luna"),
        instructions=INSTRUCTIONS,
        input=[{
            "role": "user",
            "content": [
                {"type": "input_text", "text": "List the visible clothing in this image."},
                {"type": "input_image", "image_url": f"data:{media_type};base64,{encoded}", "detail": "auto"},
            ],
        }],
        text_format=ClothingResult,
        reasoning={"effort": "none"},
        store=False,
    )
    if response.output_parsed is None:
        raise NoModelOutputError("The model did not return a clothing list.")
    return response.output_parsed
