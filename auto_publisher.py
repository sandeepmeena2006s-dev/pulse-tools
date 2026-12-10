import json
import os
import re
import time
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from playwright.sync_api import sync_playwright

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
SITE_URL = os.environ.get("SITE_URL", "https://example.pages.dev").rstrip("/")
TOOLS_JSON = Path("data/tools.json")
ANALYTICS_JSON = Path("data/analytics-summary.json")
SITEMAP_XML = Path("sitemap.xml")

COUNTRIES = ["US", "IN", "GB", "CA", "AU"]


def fetch_multi_country_trends():
    topic_countries = {}
    for geo in COUNTRIES:
        url = f"https://trends.google.com/trending/rss?geo={geo}"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=15) as resp:
                xml_data = resp.read()
            root_xml = ET.fromstring(xml_data)
            for item in root_xml.findall(".//item/title"):
                if item.text:
                    clean = item.text.strip()
                    key = re.sub(r"[^a-z0-9 ]", "", clean.lower()).strip()
                    if len(key) >= 3:
                        topic_countries.setdefault(key, {"label": clean, "geos": set()})
                        topic_countries[key]["geos"].add(geo)
        except Exception as e:
            print(f"[WARN] Trend fetch failed for {geo}: {e}")

    ranked = sorted(
        topic_countries.values(),
        key=lambda x: len(x["geos"]),
        reverse=True,
    )
    return [
        {"topic": r["label"], "countries": sorted(list(r["geos"]))}
        for r in ranked[:25]
    ]


def call_gemini(prompt: str) -> str:
    if not GEMINI_API_KEY:
        raise RuntimeError("GEMINI_API_KEY is missing in GitHub Secrets.")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={GEMINI_API_KEY}"
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.4, "responseMimeType": "application/json"},
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                body = json.loads(resp.read().decode("utf-8"))
            return body["candidates"][0]["content"]["parts"][0]["text"]
        except Exception as e:
            print(f"[WARN] Gemini attempt {attempt+1} failed: {e}")
            time.sleep(2 ** (attempt + 1))
    raise RuntimeError("Gemini API failed after retries.")


def verify_tool_with_playwright(html_path: Path) -> tuple[bool, str]:
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page(viewport={"width": 390, "height": 844})
            errors = []
            page.on("pageerror", lambda err: errors.append(str(err)))
            page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)

            page.goto(html_path.resolve().as_uri(), wait_until="domcontentloaded")
            if not page.locator("h1").count():
                browser.close()
                return False, "Missing H1 tag"

            btn = page.locator("#calcBtn, button.btn-primary").first
            if not btn.count():
                browser.close()
                return False, "Missing primary action button"

            btn.click()
            page.wait_for_timeout(300)
            out_text = page.locator("#output").inner_text().strip() if page.locator("#output").count() else ""
            browser.close()

            if errors:
                return False, f"JS runtime errors: {errors[:2]}"
            if len(out_text) < 15 or "TODO" in out_text or "undefined" in out_text.lower() or "nan" in out_text.lower():
                return False, f"Invalid or dummy output: '{out_text[:80]}'"
            return True, "Passed"
    except Exception as e:
        return False, f"Playwright exception: {e}"


def rebuild_sitemap(tools: list):
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    static_urls = ["/", "/about.html", "/privacy.html", "/terms.html", "/contact.html"]
    lines = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for u in static_urls:
        lines.append(f"  <url><loc>{SITE_URL}{u}</loc><lastmod>{today}</lastmod></url>")
    for t in tools:
        if t.get("status") == "active":
            lines.append(f"  <url><loc>{SITE_URL}/tools/{t['slug']}/</loc><lastmod>{t.get('last_checked', today)}</lastmod></url>")
    lines.append("</urlset>")
    SITEMAP_XML.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    db = json.loads(TOOLS_JSON.read_text(encoding="utf-8"))
    analytics = json.loads(ANALYTICS_JSON.read_text(encoding="utf-8")) if ANALYTICS_JSON.exists() else {}
    existing_slugs = {t["slug"] for t in db.get("tools", [])}
    trends = fetch_multi_country_trends()

    prompt = f"""
You are an autonomous Principal Software Engineer & SEO Tool Architect.
Analyze these multi-country trend signals: {json.dumps(trends[:15])}
And performance feedback signals: {json.dumps(analytics)}
Existing tool slugs (DO NOT DUPLICATE): {json.dumps(sorted(list(existing_slugs)))}

Task: Invent 1 genuinely useful, evergreen, browser-based calculator, converter, planner, or generator inspired by themes active across 4-5 countries (do NOT build news articles or empty shells).
Strict Rules:
1. Complete self-contained HTML5 + CSS + Vanilla JS (zero external CDN scripts).
2. Must include <input> fields, a primary button with id="calcBtn", and an output container with id="output".
3. Must include a working Sample Preset button and Copy Summary button.
4. Real domain math/logic only. Never output NaN, undefined, or placeholder text.
5. Include <title>, <meta name="description">, <h1>, formula explanation, and links back to "/".

Return strict JSON with keys:
{{
  "slug": "kebab-case-slug",
  "title": "Clean English Tool Title",
  "description": "140-char SEO description",
  "category": "Finance|Productivity|Education|Health|Text & Data|Developer",
  "keywords": ["kw1", "kw2", "kw3"],
  "countries": ["US", "IN", "GB", "CA", "AU"],
  "i18n": {{
    "hi": {{"title": "Hindi title", "description": "Hindi description"}},
    "es": {{"title": "Spanish title", "description": "Spanish description"}}
  }},
  "html": "<!DOCTYPE html>..."
}}
"""

    for attempt in range(2):
        raw = call_gemini(prompt)
        spec = json.loads(raw)
        slug = re.sub(r"[^a-z0-9-]", "", spec["slug"].lower()).strip("-")
        if not slug or slug in existing_slugs:
            print(f"[SKIP] Duplicate or invalid slug: {slug}")
            return

        tool_dir = Path("tools") / slug
        tool_dir.mkdir(parents=True, exist_ok=True)
        html_file = tool_dir / "index.html"
        html_file.write_text(spec["html"], encoding="utf-8")

        ok, reason = verify_tool_with_playwright(html_file)
        if ok:
            today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
            db["updated_at"] = today
            db["tools"].insert(0, {
                "slug": slug,
                "title": spec["title"],
                "description": spec["description"],
                "category": spec["category"],
                "keywords": spec.get("keywords", []),
                "countries": spec.get("countries", COUNTRIES),
                "created_at": today,
                "last_checked": today,
                "status": "active",
                "verified": True,
                "views": 1,
                "i18n": spec.get("i18n", {})
            })
            TOOLS_JSON.write_text(json.dumps(db, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            rebuild_sitemap(db["tools"])
            print(f"[PUBLISHED] {slug} verified and added.")
            return
        else:
            print(f"[FAIL] Attempt {attempt+1} failed gate: {reason}")
            html_file.unlink(missing_ok=True)
            if tool_dir.exists() and not any(tool_dir.iterdir()):
                tool_dir.rmdir()
            prompt += f"\nPrevious attempt failed validation with error: {reason}. Fix it completely."


if __name__ == "__main__":
    main()
