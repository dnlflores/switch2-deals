# Switch 2 Deal Finder

A site for browsing Black Friday 2026 Nintendo Switch 2 deals from Amazon, Walmart (via IGN), Target, Best Buy and the Nintendo eShop.
It has genre/format/retailer filters, a product page that compares retailers, a compare-all view, and a planning cart with a subtotal.

```
switch2deals            # start (if needed) and open http://127.0.0.1:4343
switch2deals stop | restart | status | logs | url
```

## Pages
- **Browse** (`#/`): filter by format (Digital / Physical / Both), genre, retailer, type (games, Switch 2 upgrade packs, DLC),
  max price, minimum discount, on-sale only, in-stock only, and sold by 2+ retailers. Filters persist while you browse.
- **Product page** (`#/game/<id>`): best overall, best digital and best physical price, a table of every offer (cheapest first),
  a price bar chart, and a **View on &lt;retailer&gt; ↗** button per offer that opens the seller's page in a new tab.
- **Compare** (`#/compare`): every game sold by 2+ retailers, one column per retailer, cheapest highlighted.
- **Cart** (`#/cart`): grouped by retailer with per-retailer subtotals, regular price, savings and the overall subtotal.
  It flags cheaper offers (with a one-click Swap) and the same game added twice. Removing an item can be undone. The cart lives in this browser's
  localStorage. It's a planning list: you still buy each item on the retailer's site.

## Data
`build_data.py` writes `data.json`:
- Amazon store page + Spawn Wave list: scraped in a browser on 2026-11-27 (`raw/amz_*.json`), Switch 2 items only.
- Walmart: prices from the IGN article (2026-11-23), in `raw/walmart_ign.json`. Walmart blocks automated checks.
  On 2026-11-27, DK Bananza (Digital) showed as out of stock.
- Target: pulled **live** from target.com's product API (the public key target.com itself uses) on every build;
  the last good result is kept in `raw/target.json` and used if Target is unreachable. Regular-price Target listings
  are added only for games that are on sale somewhere else, marked "Not discounted".
- Best Buy: browser snapshot from 2026-11-27 (`raw/bestbuy.json`, names + prices per SKU). Best Buy blocks
  non-browser requests, so it can't refresh automatically. Third-party marketplace sellers are skipped.
- Nintendo eShop: pulled **live** from nintendo.com's search index every time the build runs.
  Switch 2 games that only Amazon/Walmart have on sale also get their regular eShop price for comparison, marked "Not discounted".

The **↻ Refresh Nintendo + Target prices** button in the footer (or `POST /api/refresh`) re-runs the build.
Amazon, Walmart and Best Buy prices are snapshots: to update them, re-scrape and replace the files in `raw/`.

## Hosted copy
Live at **https://dnlflores.github.io/switch2-deals/** (GitHub Pages, repo `dnlflores/switch2-deals`).
The dnlflores.github.io user site no longer has a custom domain (danielflores.xyz is served by Cloudflare), so project sites aren't redirected there.
`.github/workflows/pages.yml` publishes only `index.html` + `data.json`. It runs on every push to `main`
and daily at 8am Eastern, rebuilding Nintendo eShop and Target prices first. To redeploy by hand:
`gh workflow run "Deploy site" -R dnlflores/switch2-deals`. The refresh button only appears on localhost.
