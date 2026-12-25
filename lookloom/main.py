import io
import logging
import os
import warnings
from pathlib import Path
from typing import Annotated, Literal

from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from openai import APIError
from PIL import Image, UnidentifiedImageError
from pydantic import BaseModel, ValidationError

from lookloom.boards import BoardAccessError, BoardLinkAmbiguous, BoardLinkError, analyze_board, list_boards, resolve_board_link
from lookloom.schemas import ClothingResult
from lookloom.vision import NoModelOutputError, identify_clothes
from lookloom.shopping import Product, ShoppingError, make_query, search_products
from lookloom.schemas import ClothingItem

load_dotenv(Path(__file__).resolve().parent.parent / ".env", override=False, interpolate=False)

logger = logging.getLogger(__name__)
app = FastAPI(title="Lookloom API", version="0.1.0")
MAX_IMAGE_BYTES = 10 * 1024 * 1024
FORMATS = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}
MAX_SEARCHES_PER_IMAGE = 5


class OutfitItem(BaseModel):
    clothing: ClothingItem
    search_query: str
    search_status: Literal["ok", "error", "skipped"]
    products: list[Product]


class OutfitResult(BaseModel):
    items: list[OutfitItem]


@app.get("/", response_class=FileResponse, include_in_schema=False)
def preview() -> FileResponse:
    return FileResponse(Path(__file__).with_name("preview.html"))


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/clothes", response_model=ClothingResult)
def extract_clothes(image: Annotated[UploadFile, File(description="JPEG, PNG, or WebP outfit image")]) -> ClothingResult:
    try:
        data = image.file.read(MAX_IMAGE_BYTES + 1)
    finally:
        image.file.close()
    if len(data) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="Image must be 10 MiB or smaller.")
    if not data:
        raise HTTPException(status_code=400, detail="Image is empty.")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data)) as picture:
                media_type = FORMATS.get(picture.format or "")
                if media_type is None:
                    raise HTTPException(status_code=415, detail="Use a JPEG, PNG, or WebP image.")
                picture.verify()
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise HTTPException(status_code=400, detail="The file is not a valid image.") from None
    if not os.environ.get("OPENAI_API_KEY"):
        raise HTTPException(status_code=503, detail="The server's OpenAI API key is not configured.")
    try:
        return identify_clothes(data, media_type)
    except (APIError, NoModelOutputError, ValidationError):
        logger.exception("Clothing identification failed")
        raise HTTPException(status_code=502, detail="Could not identify clothing. Please try again.") from None


# Separate from /clothes so identification can still be used without shopping credits.
@app.post("/outfits", response_model=OutfitResult)
def find_outfit_products(image: Annotated[UploadFile, File(description="JPEG, PNG, or WebP outfit image")]) -> OutfitResult:
    if not os.environ.get("SERPAPI_API_KEY"):
        image.file.close()
        raise HTTPException(status_code=503, detail="The server's SerpApi API key is not configured.")
    clothing = extract_clothes(image)
    items = []
    for index, item in enumerate(clothing.items):
        query = make_query(item)
        if index >= MAX_SEARCHES_PER_IMAGE:
            items.append(OutfitItem(clothing=item, search_query=query, search_status="skipped", products=[]))
            continue
        try:
            products = search_products(query)
        except ShoppingError:
            # Do not log the upstream exception: its URL may contain an API key.
            items.append(OutfitItem(clothing=item, search_query=query, search_status="error", products=[]))
        else:
            items.append(OutfitItem(clothing=item, search_query=query, search_status="ok", products=products))
    return OutfitResult(items=items)


@app.get("/boards")
def get_boards():
    if not os.environ.get("PINTEREST_ACCESS_TOKEN"):
        raise HTTPException(status_code=503, detail="Pinterest access token is not configured.")
    try:
        return {"boards": list_boards()}
    except BoardAccessError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from None


@app.post("/boards/{board_id}/analyze", include_in_schema=False)
def process_board(board_id: str):
    if not board_id.isascii() or not board_id.isdigit():
        raise HTTPException(status_code=400, detail="Board ID must be numeric.")
    for key in ("PINTEREST_ACCESS_TOKEN", "OPENAI_API_KEY", "SERPAPI_API_KEY"):
        if not os.environ.get(key):
            raise HTTPException(status_code=503, detail=f"{key} is not configured.")
    try:
        return analyze_board(board_id)
    except BoardAccessError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from None


class BoardLinkRequest(BaseModel):
    board_url: str


@app.post("/boards/analyze")
def process_board_link(request: BoardLinkRequest):
    for key in ("PINTEREST_ACCESS_TOKEN", "OPENAI_API_KEY", "SERPAPI_API_KEY"):
        if not os.environ.get(key):
            raise HTTPException(status_code=503, detail=f"{key} is not configured.")
    try:
        board = resolve_board_link(request.board_url)
        result = analyze_board(board["id"])
        return {"board": {"name": board["name"], "owner": board["owner"]}, **result}
    except BoardLinkError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None
    except BoardLinkAmbiguous as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    except BoardAccessError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from None
