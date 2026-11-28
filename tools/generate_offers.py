#!/usr/bin/env python3
"""Builds offers.json for the Cardex app. Standard library only.

Sources
  1. Flipkart Affiliate API  -> live products with exact product-page links (needs FLIPKART_AFFILIATE_ID/TOKEN).
  2. tools/manual_offers.json -> everything else: bank offers, deals for shops with no public API
     (Amazon, Myntra, Nykaa, Meesho, Swiggy, Zomato, BigBasket, Zepto, Blinkit, Tata 1mg ...).
Add more sources by writing a function that returns a list of deal dicts and adding it to SOURCES.

Safety: the app already drops expired entries and links outside each shop's own domain; this script
applies the same rules so a bad entry never reaches the file. Flipkart deals get a short expiry, so if
the job stops running they disappear on their own instead of showing stale prices.
"""
import json, os, sys, urllib.request, urllib.parse
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = Path(os.environ.get("OUT", HERE.parent / "offers.json"))
DOMAINS = {"amazon": "amazon.in", "flipkart": "flipkart.com", "meesho": "meesho.com", "nykaa": "nykaa.com",
           "myntra": "myntra.com", "ajio": "ajio.com", "tatacliq": "tatacliq.com", "croma": "croma.com",
           "reliancedigital": "reliancedigital.in", "bigbasket": "bigbasket.com", "blinkit": "blinkit.com",
           "zepto": "zeptonow.com", "swiggy": "swiggy.com", "makemytrip": "makemytrip.com",
           "bookmyshow": "bookmyshow.com", "zomato": "zomato.com", "lenskart": "lenskart.com",
           "firstcry": "firstcry.com", "tata1mg": "1mg.com", "pharmeasy": "pharmeasy.in",
           "decathlon": "decathlon.in", "goibibo": "goibibo.com", "cleartrip": "cleartrip.com",
           "easemytrip": "easemytrip.com", "ixigo": "ixigo.com", "pepperfry": "pepperfry.com",
           "purplle": "purplle.com"}
TODAY = date.today()


def http_json(url, headers=None):
    req = urllib.request.Request(url, headers=headers or {})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def safe_link(app, link):
    host = (urllib.parse.urlparse(link).hostname or "").lower()
    d = DOMAINS.get(app, "")
    return link if link.startswith("https://") and d and (host == d or host.endswith("." + d)) else ""


def expired(exp):
    try:
        return bool(exp) and date.fromisoformat(exp) < TODAY
    except ValueError:
        return False


# ---------------- Flipkart ----------------
def amount(x):
    if isinstance(x, dict):
        x = x.get("amount")
    try:
        return int(float(x))
    except (TypeError, ValueError):
        return 0


def flipkart_deals():
    fid, tok = os.environ.get("FLIPKART_AFFILIATE_ID"), os.environ.get("FLIPKART_AFFILIATE_TOKEN")
    if not (fid and tok):
        print("Flipkart: no credentials, skipped"); return []
    hdr = {"Fk-Affiliate-Id": fid, "Fk-Affiliate-Token": tok}
    cats = [c.strip() for c in os.environ.get("FLIPKART_CATEGORIES", "mobiles,televisions,laptops,shoes").split(",") if c.strip()]
    per_cat = int(os.environ.get("FLIPKART_PER_CATEGORY", "5"))
    listing = http_json(f"https://affiliate-api.flipkart.net/affiliate/api/{fid}.json", hdr)
    apis = listing["apiGroups"]["affiliate"]["apiListings"]
    deals = []
    for cat in cats:
        try:
            url = apis[cat]["availableVariants"]["v1.1.0"]["get"]
            items = http_json(url, hdr).get("productInfoList", [])
        except Exception as e:                       # one bad category must not stop the run
            print(f"Flipkart {cat}: {e}"); continue
        rows = []
        for it in items:
            base = it.get("productBaseInfoV1") or it.get("productBaseInfo") or {}
            a = base.get("productAttributes", base)
            price = amount(a.get("flipkartSpecialPrice")) or amount(a.get("sellingPrice")) or amount(a.get("flipkartSellingPrice"))
            mrp = amount(a.get("maximumRetailPrice"))
            link = a.get("productUrl", "")
            if not (a.get("inStock", True) and price > 0 and link):
                continue
            if "affid=" not in link:
                link += ("&" if "?" in link else "?") + "affid=" + urllib.parse.quote(fid)
            link = safe_link("flipkart", link)
            if not link:
                continue
            pid = (base.get("productId") or base.get("productIdentifier", {}).get("productId") or link)
            rows.append({"id": f"fk-{pid}", "app": "flipkart", "product": str(a.get("title", ""))[:160],
                         "detail": f"Flipkart price {cat}. {{product}}", "price": price,
                         "mrp": mrp if mrp >= price else 0,
                         "expiry": (TODAY + timedelta(days=3)).isoformat(),   # self-cleaning if the job stops
                         "link": link, "cardOffers": [],
                         "_disc": (mrp - price) / mrp if mrp > price else 0})
        rows.sort(key=lambda r: -r["_disc"])
        deals += rows[:per_cat]
    for d in deals:
        d.pop("_disc", None)
    print(f"Flipkart: {len(deals)} deals")
    return deals


SOURCES = [flipkart_deals]


def main():
    manual = json.loads((HERE / "manual_offers.json").read_text(encoding="utf-8"))
    deals = [d for d in manual.get("deals", []) if not expired(d.get("expiry", ""))]
    for src in SOURCES:
        try:
            deals += src()
        except Exception as e:
            print(f"{src.__name__} failed: {e}", file=sys.stderr)
    seen, uniq = set(), []
    for d in deals:
        d["link"] = safe_link(d["app"], d.get("link", ""))
        if d["app"] in DOMAINS and d.get("price", 0) > 0 and d["id"] not in seen:
            seen.add(d["id"]); uniq.append(d)
    out = {"updated": TODAY.isoformat(),
           "offers": [o for o in manual.get("offers", []) if not expired(o.get("expiry", ""))],
           "bankOffers": [b for b in manual.get("bankOffers", []) if not expired(b.get("expiry", ""))],
           "deals": uniq[:100],
           "scout": manual.get("scout", {})}      # settings for the app's shop-page scanner
    OUT.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {OUT}: {len(out['deals'])} deals, {len(out['bankOffers'])} bank offers")


if __name__ == "__main__":
    main()
