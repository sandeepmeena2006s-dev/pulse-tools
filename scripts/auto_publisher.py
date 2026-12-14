import json
import os
import re
import subprocess
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib import request
from urllib.error import HTTPError, URLError

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
TOOLS_JSON = Path("data/tools.json")
SITEMAP_XML = Path("sitemap.xml")
SITE_URL = "https://pulse-tools.sandeepmeena2006s.workers.dev"
configured_site_url = os.environ.get("SITE_URL", "").strip().rstrip("/")
SITE_URL = (
    configured_site_url
    if configured_site_url and "example.pages.dev" not in configured_site_url
    else SITE_URL
)

MODELS = [
    "gemini-3.5-flash-lite",
    "gemini-3.8-flash",
]

RETRYABLE_CODES = {429, 500, 502, 503, 504}
EXCLUDED_KEYWORDS = ("tts", "image", "audio", "robotics", "embedding", "vision")

TOPICS = [
    ("sip-step-up-calculator", "SIP Step-Up Calculator", "Finance", "Calculate mutual fund wealth with annual SIP step-up percentage."),
    ("cgpa-to-percentage-calculator", "CGPA to Percentage Calculator", "Education", "Convert 10-point and 4-point CGPA into exact percentage marks."),
    ("exam-age-limit-calculator", "Government Exam Age Limit Calculator", "Utility", "Calculate exact age in years, months, and days on a cutoff date."),
    ("fd-maturity-calculator", "FD Maturity & Interest Calculator", "Finance", "Calculate fixed deposit maturity amount and compound interest."),
    ("youtube-thumbnail-downloader", "YouTube Thumbnail Preview & Link Generator", "Creator", "Generate HD and 4K thumbnail URLs from any YouTube video link."),
    ("gst-inclusive-exclusive-calculator", "GST Inclusive & Exclusive Calculator", "Finance", "Calculate CGST, SGST, and net amount instantly."),
    ("bmi-ideal-weight-calculator", "BMI & Ideal Body Weight Calculator", "Health", "Check Body Mass Index and healthy weight range."),
    ("emi-prepayment-calculator", "Home Loan EMI & Prepayment Calculator", "Finance", "Calculate monthly EMI and interest saved via extra payments."),
]

TREND_FEEDS = {
    "Google Trends US": "https://trends.google.com/trending/rss?geo=US",
    "Google Trends UK": "https://trends.google.com/trending/rss?geo=GB",
    "Google Trends India": "https://trends.google.com/trending/rss?geo=IN",
    "Google Trends Global": "https://trends.google.com/trending/rss?geo=",
    "Reddit World News": "https://www.reddit.com/r/worldnews/.rss",
    "Reddit Global": "https://www.reddit.com/r/all/.rss",
    "Reddit Technology": "https://www.reddit.com/r/technology/.rss",
    "Reddit Gaming": "https://www.reddit.com/r/gaming/.rss",
    "Reddit Finance": "https://www.reddit.com/r/finance/.rss",
    "BBC World News": "https://feeds.bbci.co.uk/news/world/rss.xml",
    "BBC Technology": "https://feeds.bbci.co.uk/news/technology/rss.xml",
}

# Broad, stable utility formats let a feed signal interest without inventing
# dates, prices, eligibility rules, or other facts about a specific news story.
TREND_TOOL_CATALOG = [
    ("gaming-release-countdown", "Gaming Release Countdown", "Tech & Gaming",
     "Plan a game launch with a customizable countdown and release-day checklist.",
     ("game", "gaming", "playstation", "xbox", "nintendo", "steam", "release", "esports")),
    ("sports-tournament-countdown", "Sports Tournament Countdown", "Daily Utilities",
     "Count down to a tournament or fixture using a date you provide.",
     ("sports", "tournament", "football", "soccer", "cricket", "olympics", "world cup", "championship")),
    ("ai-token-cost-estimator", "AI Usage Cost Estimator", "Tech & Gaming",
     "Estimate AI usage costs from model rates and token counts entered by you.",
     ("artificial intelligence", " ai ", "llm", "chatgpt", "gemini", "model", "token")),
    ("data-storage-converter", "Data Storage Converter", "Daily Utilities",
     "Convert decimal and binary data-storage units with a clear conversion guide.",
     ("technology", "tech", "software", "cloud", "data", "storage", "computer")),
    ("tax-rate-calculator", "Tax and Take-Home Pay Estimator", "Finance",
     "Estimate tax and take-home pay using rates and allowances entered by you.",
     ("tax", "budget", "finance", "financial", "income", "federal", "revenue")),
    ("inflation-purchasing-power-calculator", "Inflation & Purchasing Power Calculator", "Finance",
     "Compare today's money with a future amount using an assumed inflation rate.",
     ("inflation", "cost of living", "interest rate", "central bank", "economy", "prices")),
    ("unit-conversion-calculator", "Everyday Unit Converter", "Daily Utilities",
     "Convert common length, weight, temperature, and volume units.",
     ("conversion", "convert", "measurement", "temperature", "unit", "weather")),
    ("exam-study-planner", "Exam Study Planner", "Education",
     "Build a daily revision plan from your exam date and available study time.",
     ("exam", "education", "school", "university", "student", "study", "admission")),
]
STATIC_PAGES = ("about.html", "contact.html", "disclaimer.html", "privacy.html", "terms.html")
SITE_ORIGIN = SITE_URL


class GeneratedHTMLParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = set()
        self.schemas = []
        self.scripts = []
        self._script_type = None
        self._script_data = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if attrs.get("id"):
            self.ids.add(attrs["id"])
        if tag == "script":
            self._script_type = attrs.get("type", "").lower()
            self._script_data = []

    def handle_data(self, data):
        if self._script_type is not None:
            self._script_data.append(data)

    def handle_endtag(self, tag):
        if tag != "script" or self._script_type is None:
            return
        script = "".join(self._script_data).strip()
        if self._script_type == "application/ld+json":
            self.schemas.append(json.loads(script))
        elif script:
            self.scripts.append(script)
        self._script_type = None
        self._script_data = []


def fetch_trends() -> list[dict[str, str]]:
    """Fetch current headlines from country-scoped Google Trends and RSS feeds."""
    trends = []
    for source, url in TREND_FEEDS.items():
        req = request.Request(
            url,
            headers={"User-Agent": "PulseToolsTrendBot/1.0 (+https://pulse-tools.sandeepmeena2006s.workers.dev)"},
        )
        try:
            with request.urlopen(req, timeout=20) as response:
                root = ET.fromstring(response.read())
            for item in root.iter():
                if item.tag.rsplit("}", 1)[-1] not in ("item", "entry"):
                    continue
                title = next(
                    (child.text.strip() for child in item
                     if child.tag.rsplit("}", 1)[-1] == "title" and child.text),
                    "",
                )
                description = next(
                    (child.text.strip() for child in item
                     if child.tag.rsplit("}", 1)[-1] in ("description", "summary")
                     and child.text),
                    "",
                )
                if title:
                    trends.append({"source": source, "title": title, "description": description})
        except (HTTPError, URLError, TimeoutError, ET.ParseError) as error:
            print(f"Trend feed unavailable ({source}): {error}")
    return trends


def match_trend_keywords(text: str, keywords: tuple[str, ...]) -> set[str]:
    normalized_text = f" {re.sub(r'[^a-z0-9]+', ' ', text.lower()).strip()} "
    return {
        keyword for keyword in keywords
        if f" {re.sub(r'[^a-z0-9]+', ' ', keyword.lower()).strip()} " in normalized_text
    }


def select_trending_topic(trends: list[dict[str, str]], existing_slugs: set[str]):
    """Return the best feed-supported tool idea, or None when no topic matches."""
    scored = []
    for slug, title, category, description, keywords in TREND_TOOL_CATALOG:
        if slug in existing_slugs:
            continue
        score = 0
        sources = set()
        matched_terms = set()
        for item in trends:
            text = f"{item['title']} {item.get('description', '')}"
            matches = match_trend_keywords(text, keywords)
            if matches:
                score += 1
                sources.add(item["source"])
                matched_terms.update(matches)
        # A trend should be corroborated by at least two distinct feed entries.
        if score >= 2:
            scored.append((score, len(sources), slug, title, category, description,
                           ", ".join(sorted(matched_terms))))
    if not scored:
        return None
    score, sources, slug, title, category, description, evidence = max(scored)
    print(f"Selected live topic from {sources} feeds ({score} matches): {evidence}")
    return slug, title, category, description


def validate_generated_html(html: str):
    if len(html) < 1500 or "<!doctype html>" not in html.lower() or "</html>" not in html.lower():
        raise RuntimeError("Generated HTML failed document validation")
    parser = GeneratedHTMLParser()
    parser.feed(html)
    if not {"calcBtn", "output"}.issubset(parser.ids):
        raise RuntimeError("Generated tool must include calcBtn and output elements")
    schema_types = {schema.get("@type") for schema in parser.schemas if isinstance(schema, dict)}
    if not {"SoftwareApplication", "FAQPage"}.issubset(schema_types):
        raise RuntimeError("Generated tool must include SoftwareApplication and FAQPage JSON-LD")
    if "URLSearchParams" not in html or "shareBtn" not in parser.ids:
        raise RuntimeError("Generated tool must support shareable input URLs")
    for script in parser.scripts:
        result = subprocess.run(
            ["node", "--check", "-"], input=script, text=True, capture_output=True
        )
        if result.returncode:
            raise RuntimeError(f"Generated JavaScript failed syntax validation: {result.stderr.strip()}")


def browser_validate_generated_html(html: str):
    """Run generated controls at target mobile widths before publishing."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as error:
        raise RuntimeError("Playwright is required for browser validation") from error

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": 390, "height": 844})
            page.set_content(html, wait_until="load")
            page.locator("#calcBtn").click()
            page.wait_for_timeout(100)
            output = page.locator("#output").inner_text().strip()
            if not output:
                raise RuntimeError("Calculate button did not produce a visible result")
            for width in (360, 390):
                page.set_viewport_size({"width": width, "height": 844})
                metrics = page.evaluate(
                    """() => ({
                      pageWidth: document.documentElement.scrollWidth,
                      viewportWidth: document.documentElement.clientWidth,
                      button: document.querySelector('#calcBtn').getBoundingClientRect()
                    })"""
                )
                if metrics["pageWidth"] > metrics["viewportWidth"] + 1:
                    raise RuntimeError(f"Generated page overflows at {width}px")
                if metrics["button"]["right"] > width + 1:
                    raise RuntimeError(f"Calculate button is clipped at {width}px")
        finally:
            browser.close()


def get_available_models() -> list[str]:
    """Fetch text-generation Gemini models supported by the current API key."""
    url = (
        "https://generativelanguage.googleapis.com/v1beta/models"
        f"?key={GEMINI_API_KEY}&pageSize=1000"
    )
    try:
        req = request.Request(url, method="GET")
        with request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))

        available = []
        for model in data.get("models", []):
            name = model.get("name", "").replace("models/", "")
            methods = model.get("supportedGenerationMethods", [])
            if (
                name.startswith("gemini-")
                and "generateContent" in methods
                and not any(k in name.lower() for k in EXCLUDED_KEYWORDS)
            ):
                available.append(name)

        ordered = [m for m in MODELS if m in available] + [
            m for m in available if m not in MODELS
        ]
        return ordered or MODELS
    except Exception as e:
        print(f"Model discovery failed: {e}")
        return MODELS


def call_gemini(prompt: str) -> str:
    if not GEMINI_API_KEY:
        raise RuntimeError("GEMINI_API_KEY is missing")

    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.3,
            "maxOutputTokens": 8192,
        },
    }

    raw_data = json.dumps(payload).encode("utf-8")
    models = get_available_models()
    errors = []

    for model in models:
        url = (
            "https://generativelanguage.googleapis.com/v1beta/"
            f"models/{model}:generateContent"
        )
        print(f"Trying Gemini model: {model}")

        for attempt in range(3):
            req = request.Request(
                url,
                data=raw_data,
                headers={
                    "Content-Type": "application/json",
                    "x-goog-api-key": GEMINI_API_KEY,
                },
                method="POST",
            )

            try:
                with request.urlopen(req, timeout=180) as resp:
                    data = json.loads(resp.read().decode("utf-8"))

                candidates = data.get("candidates", [])
                if not candidates:
                    raise RuntimeError(
                        f"{model}: No candidates returned: {json.dumps(data)[:500]}"
                    )

                parts = candidates[0].get("content", {}).get("parts", [])
                text = "".join(
                    p.get("text", "") for p in parts if "text" in p
                ).strip()

                if not text:
                    raise RuntimeError(f"{model}: Empty response")

                text = re.sub(r"^```(?:html)?\s*", "", text, flags=re.IGNORECASE)
                text = re.sub(r"\s*```$", "", text)

                print(f"SUCCESS: Generated using {model}")
                return text.strip()

            except HTTPError as e:
                body = e.read().decode("utf-8", errors="replace")
                message = f"{model}: HTTP {e.code}: {body[:400]}"
                print(message)
                errors.append(message)

                if e.code in RETRYABLE_CODES and attempt < 2:
                    wait = 3 * (attempt + 1)
                    print(f"Retrying in {wait} seconds...")
                    time.sleep(wait)
                    continue
                break

            except (URLError, TimeoutError) as e:
                message = f"{model}: Network/timeout error: {e}"
                print(message)
                errors.append(message)
                if attempt < 2:
                    time.sleep(3 * (attempt + 1))
                    continue
                break

            except Exception as e:
                message = f"{model}: {e}"
                print(message)
                errors.append(message)
                break

    raise RuntimeError("All Gemini models failed.\n" + "\n".join(errors[-10:]))


def update_sitemap(slugs: list[str], today: str):
    urls = [
        f"  <url><loc>{SITE_URL}/</loc><lastmod>{today}</lastmod><priority>1.0</priority></url>"
    ]
    for page in STATIC_PAGES:
        urls.append(
            f"  <url><loc>{SITE_URL}/{page}</loc><lastmod>{today}</lastmod><priority>0.4</priority></url>"
        )
    for slug in sorted(set(slugs)):
        urls.append(
            f"  <url><loc>{SITE_URL}/tools/{slug}/</loc><lastmod>{today}</lastmod><priority>0.8</priority></url>"
        )
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "\n".join(urls)
        + "\n</urlset>\n"
    )
    SITEMAP_XML.write_text(xml, encoding="utf-8")


def main():
    db = json.loads(TOOLS_JSON.read_text(encoding="utf-8")) if TOOLS_JSON.exists() else {"tools": []}
    existing_slugs = {t["slug"] for t in db.get("tools", [])}

    trends = fetch_trends()
    chosen = select_trending_topic(trends, existing_slugs)
    if chosen:
        evidence = [
            f"{item['source']}: {item['title']}"
            for item in trends
            if any(
                match_trend_keywords(
                    f"{item['title']} {item.get('description', '')}", topic[4]
                )
                for topic in TREND_TOOL_CATALOG
                if topic[0] == chosen[0]
            )
        ][:8]
    else:
        evidence = []
        chosen = next((topic for topic in TOPICS if topic[0] not in existing_slugs), None)
    if not chosen:
        active = [tool["slug"] for tool in db.get("tools", []) if tool.get("status") == "active"]
        update_sitemap(active, datetime.now(timezone.utc).strftime("%Y-%m-%d"))
        print("No new topic is eligible; refreshed sitemap for active tools.")
        return

    slug, title, category, desc = chosen
    related_links = "".join(
        f'<li><a href="/tools/{t["slug"]}/">{t["title"]}</a></li>'
        for t in db.get("tools", [])[:5]
    ) or '<li><a href="/">Explore All Free Calculators</a></li>'

    prompt = f"""Create a complete, standalone, mobile-responsive single-file HTML5 web tool for "{title}" ({desc}).
Requirements:
1. Clean modern CSS inside <style>, card UI, fast vanilla JS inside <script>.
2. Interactive inputs, primary calculate button with id="calcBtn", and visible result container with id="output" that shows a clear pre-calculated default result on page load AND updates on button click.
3. Add a share button with id="shareBtn" that makes a URLSearchParams link from every input and restores those inputs on page load.
4. Below the calculator card, include a clear guide with:
   - <h2>How to Use the {title}</h2> (3-4 clear bullet steps)
   - <h2>How the Formula Works & Real-Life Example</h2> (explain the exact formula and walk through a realistic numerical example in INR/standard units)
   - <h2>Frequently Asked Questions (FAQs)</h2> (5 accurate questions and answers)
   - <h2>Related Tools</h2> containing: <ul>{related_links}</ul>
5. Include valid SoftwareApplication and FAQPage JSON-LD schemas matching the tool and visible FAQs, plus proper <title> and <meta name="description">.
6. Use a crisp, light, accessible design that fits 360px and 390px mobile widths. Add clear header/footer links to Home, About, Contact, Privacy, Terms, and Disclaimer.
Return ONLY raw HTML starting with <!DOCTYPE html>."""
    if evidence:
        prompt += "\n\nCurrent live trend evidence from multiple feeds (use only as topic context; do not make unsupported factual claims):\n"
        prompt += "\n".join(f"- {item}" for item in evidence)

    html = call_gemini(prompt)
    validate_generated_html(html)
    browser_validate_generated_html(html)

    out_dir = Path("tools") / slug
    if out_dir.exists():
        raise FileExistsError(f"Refusing to overwrite an existing tool page: {slug}")
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "index.html").write_text(html, encoding="utf-8")

    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    db.setdefault("tools", []).insert(0, {
        "slug": slug,
        "title": title,
        "category": category,
        "description": desc,
        "status": "active",
        "verified": True,
        "created_at": today,
        "last_checked": today,
    })
    db["updated_at"] = today
    TOOLS_JSON.write_text(json.dumps(db, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    all_active = [t["slug"] for t in db["tools"] if t.get("status") == "active"]
    update_sitemap(all_active, today)
    print(f"Successfully generated, browser-validated, and published: {slug}")


if __name__ == "__main__":
    main()
