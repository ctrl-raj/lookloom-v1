# Lookloom

> **Status: On hold — awaiting Pinterest Trial access.** The image-to-clothes and shopping search prototype is available for local testing. The Pinterest board workflow is unfinished and cannot be verified until Pinterest approves the app. Lookloom is coming soon.

Website: https://ctrl-raj.github.io/lookloom-v1/

Python backend for turning an outfit inspiration image into a list of visible clothing. It uses GPT-6 Luna through the OpenAI API. A frontend can be added separately later.

## Get started

Requires Python 3.10+ and an OpenAI API key with access to `gpt-6-luna`. API usage is billed separately from ChatGPT.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[test]'
# Fill in .env with your keys before starting the server.
uvicorn lookloom.main:app --reload
```

The server loads the project-root `.env` file on startup. Add your keys there (see `.env.example`), then restart the server after edits. Existing environment variables take precedence; unset older shell values if necessary. Never share or commit `.env`. Set `OPENAI_MODEL` to override the default model.

## Analyze an image

```sh
curl -X POST http://127.0.0.1:8000/clothes \
  -F 'image=@/path/to/outfit.jpg'
```

The multipart field must be named `image`; JPEG, PNG and WebP files up to 10 MiB are accepted. Example response:

```json
{
  "items": [
    {"category": "shirt", "color": "white", "pattern": "solid", "description": "A white button-up shirt."},
    {"category": "trousers", "color": "black", "pattern": null, "description": "Black straight-leg trousers."}
  ]
}
```

An image with no visible clothing returns `{"items": []}`. Shoes and accessories are excluded. The model can make mistakes, so descriptions should be checked against the image. Uploaded images are sent to OpenAI for analysis; the application does not save them, and requests set `store=false`.

The interactive API documentation is at `http://127.0.0.1:8000/docs`; `GET /health` checks the server. This is a local MVP with no authentication or rate limiting; add those before exposing it publicly. No browser CORS configuration is included yet.

## Tests

```sh
python -m unittest discover -s tests -v
```

Tests mock OpenAI and do not require an API key or make paid requests. To verify the actual model, run the server with a valid key and submit an image.

## Find similar products

Set `SERPAPI_API_KEY` in `.env`, then restart the server. Submit the same image to the full pipeline:

```sh
curl -X POST http://127.0.0.1:8000/outfits -F 'image=@/path/to/outfit.jpg'
```

For each garment, the response contains `clothing`, the `search_query`, a `search_status`, and up to five `products` with their title, source, price, URL, and thumbnail when available. Results are Google Shopping matches for India; links can point to Google rather than directly to a shop. Product matching is based on text, not visual similarity, and results are not guaranteed to be in stock or match the photo.

The endpoint runs at most five SerpApi searches per image. Additional garments are returned with `search_status: "skipped"`; a failed search has `search_status: "error"`, while a successful search (including zero results) has `search_status: "ok"`. Empty outfits return no items and make no shopping calls. A missing SerpApi key returns HTTP 503 before calling OpenAI. Each uncached successful search can consume one SerpApi credit; OpenAI usage is separate.

For a visual test, open `http://127.0.0.1:8000/`, upload an outfit image, and review product thumbnails and links grouped by garment. Both API keys must be set in the server environment.

## Analyze an owned Pinterest board (test backend)

Pinterest API access requires an approved developer app and a business account. For testing, obtain a production test token with `boards:read` and `pins:read` from your Pinterest app. Set `PINTEREST_ACCESS_TOKEN`, `OPENAI_API_KEY`, and `SERPAPI_API_KEY` in `.env`, then restart it. The app does not implement user sign-in or token refresh yet. Never commit tokens.

Use the local preview page or call `POST /boards/analyze` with JSON `{"board_url": "https://www.pinterest.com/username/board-name/"}`. The server finds the board using the authorized account’s Pinterest board list. This compares the link’s owner and slug with board owner and name; Pinterest’s API does not document a canonical slug lookup, so renamed, duplicate, or unusual names may not resolve. Short `pin.it` links and section links are not supported. `GET /boards` also lists accessible boards. The response lists each grouped garment, its source Pin IDs, product results, and skipped or failed Pins. It follows Pinterest pagination, recognizes single-image Pins, and reports other types as skipped. Identical image bytes are analyzed once; clothing descriptions are grouped using the model before one search per group. If grouping fails, `deduplication_fallback` is true and product searches are skipped to avoid accidental extra usage.

This first version processes the entire board synchronously; large boards may take a long time and incur one OpenAI analysis per distinct image plus one SerpApi search per grouped garment. It has no background jobs, progress updates, or per-run spending cap. Model grouping can merge different clothes or fail to merge similar items. Uploaded Pinterest images are sent to OpenAI; product search phrases are sent to SerpApi. Only use the local test server with accounts and content you are authorized to access.
