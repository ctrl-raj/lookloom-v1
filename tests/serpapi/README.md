# SerpApi shopping experiment

`black-straight-leg-trousers.json` is the manually shared, restricted response from a Google Shopping search in India. It is a historical sample, not a live catalog; prices and links can change.

Run a new search with a SerpApi key exported in your shell:

```sh
sh tests/serpapi/search.sh 'black straight leg trousers'
```

The request returns at most five shopping results and three inline results, including title, seller, price and link when available. Each uncached successful search may use a SerpApi credit. Do not save or commit API keys or raw responses containing secrets. Google product links are not guaranteed to lead directly to a retailer.
