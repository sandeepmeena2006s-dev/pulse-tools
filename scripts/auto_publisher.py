import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib import request
from urllib.error import HTTPError, URLError

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
TOOLS_JSON = Path("data/tools.json")
SITEMAP_XML = Path("sitemap.xml")
SITE_URL = "https://pulse-tools.sandeepmeena2006s.workers.dev"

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
    for s in slugs:
        urls.append(
            f"  <url><loc>{SITE_URL}/tools/{s}/</loc><lastmod>{today}</lastmod><priority>0.8</priority></url>"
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
1. Clean modern CSS inside <style>, card UI, fast vanilla JS inside <script>.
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
    if len(html) < 1500 or "<!doctype html>" not in html.lower() or "</html>" not in html.lower():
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
        "verified": False,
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
