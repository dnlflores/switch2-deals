#!/usr/bin/env python3
"""Build data.json for the Switch 2 deals site.

Sources
- raw/amz_store.json   Amazon store-preview page (link 1), scraped with a browser
- raw/amz_list.json    Spawn Wave Amazon list (link 2), scraped with a browser
- raw/amz_pdp.json     Amazon product pages checked one by one (titles/prices)
- raw/walmart_ign.json Walmart Switch 2 deals from the IGN article (link 3)
- Nintendo eShop       queried LIVE from Nintendo's public Algolia search index
                       every time this script runs (link 4)

Only Nintendo Switch 2 products are kept.
Run:  python3 build_data.py   (rewrites data.json; the site picks it up on reload)
"""
from __future__ import annotations

import html
import json
import re
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RAW = ROOT / "raw"

ALGOLIA_URL = "https://U3B6GR4UA3-dsn.algolia.net/1/indexes/*/queries"
ALGOLIA_HEADERS = {
    "x-algolia-application-id": "U3B6GR4UA3",
    "x-algolia-api-key": "a29c6927638bfd8cee23993e51e721c9",  # public search-only key used by nintendo.com
    "content-type": "application/json",
}
ATTRS = ["title", "url", "price", "editions", "gameGenreLabels", "dlcType", "topLevelFilters",
         "productImageSquare", "productImage", "releaseDate", "softwarePublisher", "eshopDetails",
         "nsuid", "description", "playerCount", "contentRating", "isUpgrade", "corePlatforms"]


def algolia(params: dict) -> dict:
    body = json.dumps({"requests": [{"indexName": "store_game_en_us",
                                      "params": urllib.parse.urlencode(params)}]}).encode()
    req = urllib.request.Request(ALGOLIA_URL, data=body, headers=ALGOLIA_HEADERS)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)["results"][0]


# ---------------------------------------------------------------- normalising
EDITION_RE = re.compile(
    r"\b(super\s+)?(digital\s+)?(deluxe|ultimate|premium|standard|day\s*1|launch|feral|pawsome|ninja|"
    r"immortal|explorer|headliners|years\s*1-2\s*fighters|tarnished|gold|steelbook|cozy|holiday\s+play|"
    r"signature)\s+edition\b", re.I)
UPGRADE_RE = re.compile(r"\bupgrade\s*(pack|pass)?\b", re.I)


def norm_key(title: str) -> str:
    t = title.lower()
    t = re.sub(r"[™®©]", "", t)
    t = re.sub(r"\[[^\]]*\]|\([^)]*\)", " ", t)            # [Digital Code], (Digital), (PS5)
    t = t.split("|")[0]                                     # "It Takes Two | Nintendo Switch 2 |Cartridge"
    t = re.sub(r"nintendo switch\s*2\s*edition(\s*upgrade\s*(pack|pass))?", " ", t)
    t = re.sub(r"for (nintendo )?switch\s*2.*$", " ", t)
    t = re.sub(r"nintendo switch\s*2", " ", t)
    t = re.sub(r"\bnintendo switch\b", " ", t)
    t = EDITION_RE.sub(" ", t)
    t = re.sub(r"\bea sports\b", " ", t)
    t = re.sub(r"\bu\.?s\.? version\b", " ", t)
    t = re.sub(r"['’]", "", t)                              # director's / director’s / directors
    t = re.sub(r"[^a-z0-9]+", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    return ALIASES.get(t, t)


ALIASES = {"nick toons the dice of destiny": "nicktoons the dice of destiny"}


def clean_title(title: str) -> str:
    """Display name for a game group."""
    t = re.sub(r"\s*\[[^\]]*\]|\s*\((Digital|PS5|Target Exclusive)\)", "", title)
    t = t.split("|")[0]
    t = re.sub(r"\s*[-–—]\s*Nintendo Switch™?\s*2(\s*Edition)?\s*$", "", t)
    t = re.sub(r"\s*[-–—]?\s*Nintendo Switch™?\s*2\s*Edition", "", t)
    t = re.sub(r"\s+for (Nintendo )?Switch™?\s*2", "", t)
    t = re.sub(r"\s*[-–—]\s*(Standard|Deluxe|Day 1) Edition\s*$", "", t)
    t = re.sub(r"[™®]", "", t)
    return re.sub(r"\s+", " ", t).strip(" -–")


def money(s) -> float | None:
    if s is None:
        return None
    m = re.search(r"\$?([\d,]+\.\d{2})", str(s))
    return float(m.group(1).replace(",", "")) if m else None


def nintendo_img(h: dict) -> str | None:
    if h.get("productImageSquare"):
        return h["productImageSquare"]
    if h.get("productImage"):
        return ("https://assets.nintendo.com/image/upload/ar_16:9,c_lpad,w_656/b_white/f_auto/q_auto/"
                + h["productImage"])
    return None


# ---------------------------------------------------------------- collectors
def amazon_offers() -> list[dict]:
    store = json.loads((RAW / "amz_store.json").read_text())
    lst = json.loads((RAW / "amz_list.json").read_text())
    pdp = json.loads((RAW / "amz_pdp.json").read_text())
    offers, seen = [], set()

    def add(asin, title, price, reg, img, in_stock=True, source="Amazon store page", note=None):
        if asin in seen:
            return
        seen.add(asin)
        digital = "digital code" in title.lower()
        offers.append({
            "retailer": "Amazon", "format": "digital" if digital else "physical",
            "title": title, "price": price, "regPrice": reg if reg and price and reg > price else None,
            "url": f"https://www.amazon.com/dp/{asin}", "img": img, "inStock": in_stock,
            "source": source, "note": note, "id": f"amz-{asin}",
        })

    for it in store:
        title = pdp.get(it["asin"], {}).get("title") or it["title"] or ""
        if "switch 2" not in title.lower():
            continue
        text = it.get("text") or ""
        m = re.search(r"(?:List Price|Typical price):\s*Strike through - (?:List Price|Typical price):\s*\$([\d,.]+)", text)
        reg = float(m.group(1).replace(",", "")) if m else None
        add(it["asin"], title, money(it["price"]), reg, it["img"],
            in_stock="out of stock" not in text.lower(),
            note="Amazon Black Friday Deal" if "Black Friday Deal" in text else None)

    for it in lst:
        p = pdp.get(it["asin"], {})
        title = p.get("title") or it["text"]
        add(it["asin"], title, money(p.get("price")), money(p.get("basis")), p.get("img") or it["img"],
            source="Spawn Wave Amazon list")

    # IGN's Amazon link for Jamboree TV turned out to be a digital code; live price checked on the PDP.
    p = pdp["B0FFDKS1NW"]
    add("B0FFDKS1NW", p["title"], money(p["price"]), money(p["basis"]), p["img"],
        source="IGN article (Amazon link)", note="IGN listed $30 on Nov 23; Amazon showed $59.99 on Nov 27")
    return offers


def walmart_offers() -> list[dict]:
    d = json.loads((RAW / "walmart_ign.json").read_text())
    out = []
    for i, it in enumerate(d["items"]):
        out.append({
            "retailer": "Walmart", "format": it["format"], "title": it["title"], "price": it["price"],
            "regPrice": it["regPrice"], "url": it["url"], "img": it["img"],
            "inStock": it.get("inStock", True), "source": "IGN article (Nov 23)",
            "note": it.get("note") or "Price as reported by IGN; add to cart on Walmart to see it",
            "id": f"wmt-{it['url'].rsplit('/', 1)[-1]}",
        })
    return out


# ---- Target: live from target.com's own product API (public key used by target.com); snapshot fallback
TARGET_KEY = "9f36aeafbe60771e321a7cc95a78140772ab3e96"
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/140.0.0.0 Safari/537.36")


def target_fetch() -> list[dict]:
    prods, off = [], 0
    while True:
        q = {"count": 24, "default_purchasability_filter": "true", "include_sponsored": "false",
             "keyword": "nintendo switch 2 games", "offset": off, "page": "/s/nintendo switch 2 games",
             "platform": "desktop", "pricing_store_id": "2845", "store_ids": "2845", "zip": "21224",
             "visitor_id": "01A21E06C9A30200B972CC6FB3AA67D7", "key": TARGET_KEY, "channel": "WEB",
             "faceted_value": "4bmrplnph40"}  # Compatibility: Nintendo Switch 2
        req = urllib.request.Request(
            "https://redsky.target.com/redsky_aggregations/v1/web/plp_search_v2?" + urllib.parse.urlencode(q),
            headers={"User-Agent": UA, "Origin": "https://www.target.com", "Referer": "https://www.target.com/"})
        with urllib.request.urlopen(req, timeout=30) as r:
            d = json.load(r)["data"]["search"]
        prods += d["products"]
        off += 24
        if off >= d["search_response"]["metadata"]["total_results"] or not d["products"]:
            break
    slim = []
    for p in prods:
        it = p["item"]
        if it.get("product_classification", {}).get("item_type", {}).get("name") != "Video Games":
            continue
        fmt = next((re.sub(r"<[^>]+>", "", b).split(":", 1)[1].strip() for b in
                    it["product_description"].get("bullet_descriptions") or [] if b.startswith("<B>Format:")), None)
        slim.append({"tcin": p["tcin"], "title": html.unescape(it["product_description"]["title"]),
                     "url": it["enrichment"]["buy_url"], "img": it["enrichment"]["image_info"]["primary_image"]["url"],
                     "format": fmt, "price": p.get("price") or {}})
    return slim


def target_offers() -> tuple[list[dict], list[dict], str]:
    """(on-sale offers, regular-price offers for comparison, 'live'|'snapshot')."""
    try:
        items, how = target_fetch(), "live"
        (RAW / "target.json").write_text(json.dumps(items, indent=1, ensure_ascii=False))
    except Exception as e:  # blocked or down: keep the last good snapshot
        print(f"target live fetch failed ({e}); using raw/target.json", file=sys.stderr)
        items, how = json.loads((RAW / "target.json").read_text()), "snapshot"
    sale, ref, seen = [], [], set()
    for it in items:
        pr, title = it["price"], it["title"]
        if it["tcin"] in seen or "switch 2" not in title.lower() or pr.get("current_retail") is None:
            continue
        seen.add(it["tcin"])
        on_sale = pr.get("formatted_current_price_type") == "sale" and pr.get("reg_retail", 0) > pr["current_retail"]
        fmt = (it.get("format") or "").lower()
        o = {"retailer": "Target", "format": "digital" if fmt == "digital" else "physical", "title": title,
             "price": pr["current_retail"], "regPrice": pr.get("reg_retail") if on_sale else None,
             "url": it["url"], "img": it["img"] + "?wid=500&hei=500&qlt=80&fmt=webp", "inStock": True,
             "source": "Target deals" if on_sale else "Target (regular price, not on sale)",
             "note": ("Download code in box" if "code" in fmt else None) if on_sale else
                     "Not on sale at Target right now, shown for comparison",
             "id": f"tgt-{it['tcin']}", "kind": "upgrade" if UPGRADE_RE.search(title) else "game"}
        (sale if on_sale else ref).append(o)
    return sale, ref, how


# ---- Best Buy: browser snapshot (Best Buy blocks non-browser clients)
def bestbuy_offers() -> list[dict]:
    d = json.loads((RAW / "bestbuy.json").read_text())
    out = []
    for sku, pr in d["prices"].items():
        n = d["names"].get(sku)
        if not n or pr.get("skuType") == "marketplace" or pr.get("currentPrice") is None:
            continue  # third-party marketplace sellers are skipped
        title = n["skushortlabel"]
        digital = "[digital]" in title.lower() or pr.get("skuType") == "game"
        reg = pr.get("regularPrice")
        out.append({
            "retailer": "Best Buy", "format": "digital" if digital else "physical", "title": title,
            "price": pr["currentPrice"], "regPrice": reg if reg and reg > pr["currentPrice"] else None,
            "url": "https://www.bestbuy.com" + n["pdpUrl"],
            "img": f"https://pisces.bbystatic.com/image2/{n['imageUrl']};maxHeight=500;maxWidth=500;format=webp",
            "inStock": pr.get("dotComDisplayStatus", "active") == "active",
            "source": "Best Buy deals", "note": "Download code in box" if "code in box" in title.lower() else None,
            "id": f"bby-{sku}", "kind": "upgrade" if UPGRADE_RE.search(title) else "game",
        })
    return out


def nintendo_hit_to_offer(h: dict, on_sale: bool) -> dict:
    p = h["price"]
    end = (h.get("eshopDetails") or {}).get("discountPriceEnd")
    if h.get("isUpgrade") or "Upgrade pack" in (h.get("editions") or []):
        kind = "upgrade"
    elif h.get("dlcType") in ("Individual", "Bundle") or "DLC" in (h.get("topLevelFilters") or []):
        kind = "dlc"
    else:
        kind = "game"
    return {
        "retailer": "Nintendo eShop", "format": "digital", "title": h["title"],
        "price": p["finalPrice"], "regPrice": p["regPrice"] if p.get("discounted") else None,
        "url": "https://www.nintendo.com" + h["url"], "img": nintendo_img(h), "inStock": True,
        "source": "Nintendo sales & deals" if on_sale else "Nintendo eShop (regular price, not on sale)",
        "note": None if on_sale else "Not on sale at Nintendo right now, shown for comparison",
        "saleEnds": end, "id": f"nin-{h.get('nsuid') or h['url']}", "kind": kind,
        "_genres": h.get("gameGenreLabels") or [], "_publisher": h.get("softwarePublisher"),
        "_desc": h.get("description"), "_release": h.get("releaseDate"),
        "_players": h.get("playerCount"), "_rating": (h.get("contentRating") or {}).get("label"),
    }


def nintendo_deals() -> list[dict]:
    hits, page = [], 0
    while True:
        r = algolia({"query": "", "hitsPerPage": 100, "page": page, "attributesToRetrieve": json.dumps(ATTRS),
                     "filters": 'topLevelFilters:"Deals" AND corePlatforms:"Nintendo Switch 2"'})
        hits += r["hits"]
        page += 1
        if page >= r["nbPages"]:
            break
    return [nintendo_hit_to_offer(h, True) for h in hits]


def nintendo_lookup(title: str) -> dict | None:
    """Best Switch 2 eShop record whose normalised title equals ours."""
    key = norm_key(title)
    r = algolia({"query": clean_title(title)[:80], "hitsPerPage": 12, "attributesToRetrieve": json.dumps(ATTRS),
                 "filters": 'corePlatforms:"Nintendo Switch 2"'})
    cands = [h for h in r["hits"] if norm_key(h["title"]) == key and not h.get("isUpgrade")
             and h.get("dlcType") not in ("Individual", "Bundle")]
    if not cands:
        return None
    cands.sort(key=lambda h: (h.get("dlcType") == "ROM Bundle", len(h["title"])))
    return cands[0]


def genre_lookup(title: str) -> dict | None:
    """Any-platform eShop record (for genres/description) matching the normalised title."""
    key = norm_key(title)
    r = algolia({"query": key[:80], "hitsPerPage": 15, "attributesToRetrieve": json.dumps(ATTRS)})
    hits = [h for h in r["hits"] if h.get("gameGenreLabels")]
    for h in hits:
        if norm_key(h["title"]) == key:
            return h
    for h in hits:  # deluxe/premium titles with a subtitle: fall back to the base game
        k = norm_key(h["title"])
        if len(k) >= 6 and key.startswith(k + " "):
            return h
    return None


# Hand-filled genres for the few titles Nintendo's index has no genre for.
GENRE_OVERRIDES = {
    "ninja baseball league man bases loaded": ["Action", "Sports"],
    "tales of arise beyond the dawn": ["Action", "Role playing"],
    "toy story retro roundup toy story 3 complete edition double pack": ["Action", "Adventure"],
    "call of duty modern warfare 4": ["Action", "Shooting"],
    "fortnite darkfire ice bundle": ["Action", "Shooting"],
    "just dance decades of hits limited edition": ["Music", "Party"],
}

# ---------------------------------------------------------------- assemble
def main() -> int:
    offers = amazon_offers() + walmart_offers()
    for o in offers:
        o["kind"] = "game"
    tgt_sale, tgt_ref, tgt_how = target_offers()
    bby = bestbuy_offers()
    nin = nintendo_deals()
    offers += tgt_sale + bby + nin
    print(f"amazon+walmart: {len(offers) - len(nin) - len(tgt_sale) - len(bby)}  target: {len(tgt_sale)} on sale "
          f"({tgt_how})  best buy: {len(bby)}  nintendo deals: {len(nin)}")

    groups: dict[str, dict] = {}

    def gkey(o):
        if o["kind"] == "upgrade":
            return "upgrade::" + norm_key(UPGRADE_RE.sub(" ", o["title"]))
        k = norm_key(o["title"])
        return k if o["kind"] == "game" else f"{o['kind']}::{k}::{o['id']}"

    for o in offers:
        k = gkey(o)
        g = groups.setdefault(k, {"key": k, "kind": o["kind"], "offers": []})
        g["offers"].append(o)

    # Target regular prices only for games already on sale somewhere else (comparison, not a deal)
    for o in tgt_ref:
        g = groups.get(gkey(o))
        if g and not any(x["retailer"] == "Target" for x in g["offers"]):
            g["offers"].append(o)

    # eShop reference price for games that only other retailers have on sale
    for k, g in groups.items():
        if g["kind"] != "game" or any(o["retailer"] == "Nintendo eShop" for o in g["offers"]):
            continue
        h = nintendo_lookup(g["offers"][0]["title"])
        if h and h["price"].get("finalPrice") is not None:
            g["offers"].append(nintendo_hit_to_offer(h, bool(h["price"].get("discounted"))))

    out = []
    for k, g in groups.items():
        offs = g["offers"]
        genres = sorted({x for o in offs for x in o.get("_genres", [])})
        meta = next((o for o in offs if o.get("_desc")), None) \
            or next((o for o in offs if o.get("_publisher")), None)
        if not genres and g["kind"] == "game":
            h = genre_lookup(offs[0]["title"])
            if h:
                genres = h.get("gameGenreLabels") or []
                meta = meta or nintendo_hit_to_offer(h, False)
        if not genres and k in GENRE_OVERRIDES:
            genres = GENRE_OVERRIDES[k]
        # base-game genres for upgrade packs
        if not genres and g["kind"] == "upgrade":
            base = groups.get(k.split("::", 1)[1].split("::")[0])
            if base:
                genres = sorted({x for o in base["offers"] for x in o.get("_genres", [])})
            if not genres:
                h = genre_lookup(k.split("::", 1)[1])
                genres = (h or {}).get("gameGenreLabels") or []
        # display name: games use the shortest cleaned title (the plain edition); upgrades keep Nintendo's name
        if g["kind"] == "game":
            name = sorted((clean_title(o["title"]) for o in offs), key=lambda t: (len(t), t.isupper()))[0]
        else:
            name_src = sorted(offs, key=lambda o: (o["retailer"] != "Nintendo eShop", len(o["title"])))[0]["title"]
            name = name_src.replace("™", "").replace("®", "")
        img = next((o["img"] for o in offs if o["retailer"] == "Nintendo eShop" and o.get("img")), None) \
            or next((o["img"] for o in offs if o.get("img")), None)
        out.append({
            "id": re.sub(r"[^a-z0-9]+", "-", k.lower()).strip("-")[:90],
            "name": name, "kind": g["kind"], "genres": genres or ["Other"], "img": img,
            "description": meta.get("_desc") if meta else None,
            "publisher": meta.get("_publisher") if meta else None,
            "release": meta.get("_release") if meta else None,
            "players": meta.get("_players") if meta else None,
            "rating": meta.get("_rating") if meta else None,
            "offers": [{kk: vv for kk, vv in o.items() if not kk.startswith("_")} for o in offs],
        })

    out.sort(key=lambda g: g["name"].lower())
    data = {
        "generated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "sources": [
            {"name": "Amazon store page (Switch 2 items)", "url": "https://www.amazon.com/stores/page/preview?isSlp=1&isPreview=1",
             "checked": "2026-11-27", "how": "scraped in a browser"},
            {"name": "Spawn Wave Amazon list", "url": "https://www.amazon.com/shop/spawnwave/list/P1OWFVM9DZ2W",
             "checked": "2026-11-27", "how": "scraped in a browser"},
            {"name": "IGN: Walmart $30 Switch 2 deals", "url": "https://www.ign.com/articles/walmart-drops-a-whole-bunch-ps5-and-switch-2-games-to-just-30-for-a-limited-time-black-friday-2026",
             "checked": "2026-11-23 (article date)", "how": "Walmart blocked live checks; prices are IGN's"},
            {"name": "Target: Switch 2 games on sale", "url": "https://www.target.com/s?searchTerm=nintendo+switch+2+games",
             "checked": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC") if tgt_how == "live" else "last good snapshot",
             "how": "live from target.com's product API" if tgt_how == "live" else "target.com unreachable at build time; snapshot"},
            {"name": "Best Buy: Switch 2 games on sale", "url": "https://www.bestbuy.com/site/searchpage.jsp?id=pcat17071&qp=currentoffers_facet%3DCurrent+Deals%7EOn+Sale%5Eplatformcompatibilitymv_facet%3DCompatible+Platform%7ENintendo+Switch+2&st=nintendo+switch+2+games",
             "checked": "2026-11-27", "how": "scraped in a browser (Best Buy blocks automated refreshes); marketplace sellers skipped"},
            {"name": "Nintendo eShop sales & deals", "url": "https://www.nintendo.com/us/store/sales-and-deals/",
             "checked": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"), "how": "live from nintendo.com search index"},
        ],
        "games": out,
    }
    (ROOT / "data.json").write_text(json.dumps(data, indent=1, ensure_ascii=False))
    n_off = sum(len(g["offers"]) for g in out)
    multi = sum(1 for g in out if len({o["retailer"] for o in g["offers"]}) > 1)
    print(f"wrote data.json: {len(out)} products, {n_off} offers, {multi} sold by 2+ retailers")
    return 0


if __name__ == "__main__":
    sys.exit(main())
