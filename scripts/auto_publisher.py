import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from playwright.sync_api import sync_playwright

TOOLS_JSON = Path("data/tools.json")
BACKUP_DIR = Path(".backups")


def check_page(html_path: Path) -> tuple[bool, str]:
    if not html_path.exists() or html_path.stat().st_size < 500:
        return False, "Missing or empty HTML file"
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page(viewport={"width": 390, "height": 844})
            errors = []
            page.on("pageerror", lambda err: errors.append(str(err)))
            page.goto(html_path.resolve().as_uri(), wait_until="domcontentloaded")
            btn = page.locator("#calcBtn, button.btn-primary").first
            if btn.count():
                btn.click()
                page.wait_for_timeout(200)
            out = page.locator("#output").inner_text().strip() if page.locator("#output").count() else ""
            browser.close()
            if errors:
                return False, f"JS error: {errors[0]}"
            if len(out) < 10 or "nan" in out.lower() or "undefined" in out.lower():
                return False, "Broken output on button click"
            return True, "Healthy"
    except Exception as e:
        return False, str(e)


def main():
    db = json.loads(TOOLS_JSON.read_text(encoding="utf-8"))
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    BACKUP_DIR.mkdir(exist_ok=True)

    for tool in db.get("tools", []):
        if tool.get("status") != "active":
            continue
        slug = tool["slug"]
        html_file = Path("tools") / slug / "index.html"
        if html_file.exists():
            shutil.copy2(html_file, BACKUP_DIR / f"{slug}.html.bak")

        ok, msg = check_page(html_file)
        tool["last_checked"] = today
        if ok:
            tool["verified"] = True
            print(f"[OK] {slug}: {msg}")
        else:
            print(f"[QUARANTINE] {slug}: {msg}")
            tool["verified"] = False
            tool["status"] = "archived"

    db["updated_at"] = today
    TOOLS_JSON.write_text(json.dumps(db, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
