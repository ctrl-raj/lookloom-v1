#!/bin/sh
# Usage: SERPAPI_API_KEY=... ./search.sh [clothing search]
set -eu
: "${SERPAPI_API_KEY:?Set SERPAPI_API_KEY in your environment}"
query=${1:-black straight leg trousers}
curl -fsSG 'https://serpapi.com/search' \
  --data-urlencode 'engine=google_shopping' \
  --data-urlencode "q=$query" \
  --data-urlencode 'gl=in' \
  --data-urlencode 'hl=en' \
  --data-urlencode 'json_restrictor=error,shopping_results[0:5].{title,source,price,product_link},inline_shopping_results[0:3].{title,source,price,link}' \
  --data-urlencode "api_key=$SERPAPI_API_KEY" \
  | python3 -m json.tool
