import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib import error, request

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
TOOLS_JSON = Path("data/tools.json")
SITEMAP_XML = Path("sitemap.xml")
SITE_URL = "https://pulse-tools.sandeepmeena2006s.workers.dev"

MODELS = [
    "gemini-3.8-flash",
    "gemini-3.5-flash-lite",
    "gemini-3.5-flash",
    "gemini-3.0-flash",
]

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


def discover_models() -> list[str]:
    found = list(MODELS)
    try:
        url = f"https://generativelanguage.googleapis.com/v1beta/models?key={GEMINI_API_KEY}"
        with request.urlopen(url, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        for m in data.get("models", []):
            name = m.get("name", "").replace("models/", "")
            methods = m.get("supportedGenerationMethods", [])
            if "generateContent" in methods and "gemini" in name and "embedding" not in name:
                if name not in found:
                    found.append(name)
    except Exception as e:
        print(f"ListModels warning: {e}")
    return found


def call_gemini(prompt: str) -> str:
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.4, "maxOutputTokens": 8192},
    }
    raw_data = json.dumps(payload).encode("utf-8")
    last_err = None

    for model in discover_models():
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={GEMINI_API_KEY}"
        req = request.Request(
            url,
            data=raw_data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with request.urlopen(req, timeout=60) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            text = data["candidates"][0]["content"]["parts"][0]["text"]
            text = re.sub(r"^```html\s*", "", text.strip(), flags=re.IGNORECASE)
            text = re.sub(r"\s*```$", "", text.strip())
            print(f"Generated using model: {model}")
            return text.strip()
        except error.HTTPError as e:
            body = e.read().decode("utf-8", errors="ignore")
            print(f"Model {model} returned HTTP {e.code}: {body[:200]}")
            last_err = e
            if e.code in (404, 400, 429):
                continue
            raise

    raise RuntimeError(f"All Gemini models failed. Last error: {last_err}")


def update_sitemap(slugs: list[str], today: str):
    urls = [
        f"  <url><loc>{SITE_URL}/</loc><lastmod>{today}</lastmod><priority>1.0</priority></url>"
    ]
    for s in slugs:
        urls.append(f"  <url><loc>{SITE_URL}/tools/{s}/</loc><lastmod>{today}</lastmod><priority>0.8</priority></url>")
    xml = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + "\n".join(urls) + "\n</urlset>\n"
    SITEMAP_XML.write_text(xml, encoding="utf-8")


def main():
    if not GEMINI_API_KEY:
        raise RuntimeError("GEMINI_API_KEY is missing")

    db = json.loads(TOOLS_JSON.read_text(encoding="utf-8")) if TOOLS_JSON.exists() else {"tools": []}
    existing_slugs = {t["slug"] for t in db.get("tools", [])}

    chosen = next((t for t in TOPICS if t[0] not in existing_slugs), None)
    if not chosen:
        print("All predefined topics already published.")
        return

    slug, title, category, desc = chosen
    related_links = "".join(
        f'<li><a href="/tools/{t["slug"]}/">{t["title"]}</a></li>'
        for t in db.get("tools", [])[:5]
    ) or '<li><a href="/">Explore All Free Calculators</a></li>'

    prompt = f"""Create a complete, standalone, mobile-responsive single-file HTML5 web tool for "{title}" ({desc}).
Requirements:
1. Clean modern CSS inside <style>, dark/light friendly card UI, fast vanilla JS inside <script>.
2. Interactive inputs, primary calculate button with id="calcBtn", and visible result container with id="output" that shows a clear pre-calculated default result on page load AND updates on button click.
3. Below the calculator card, include an SEO-rich detailed guide (500+ words) with:
   - <h2>How to Use the {title}</h2> (3-4 clear bullet steps)
   - <h2>How the Formula Works & Real-Life Example</h2> (explain the exact formula and walk through a realistic numerical example in INR/standard units)
   - <h2>Frequently Asked Questions (FAQs)</h2> (5 detailed questions and answers)
   - <h2>Related Tools</h2> containing: <ul>{related_links}</ul>
4. Include valid FAQPage JSON-LD schema inside <script type="application/ld+json"> matching the 5 FAQs, plus proper <title> and <meta name="description">.
5. Include a top navigation link back to Home (href="/").
Return ONLY raw HTML starting with <!DOCTYPE html>."""

    html = call_gemini(prompt)
    if len(html) < 1500 or "<!doctype html>" not in html.lower():
        raise RuntimeError("Generated HTML failed validation")

    out_dir = Path("tools") / slug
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
    print(f"Successfully generated and published: {slug}")


if __name__ == "__main__":
    main()
