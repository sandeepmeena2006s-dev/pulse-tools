import json
from datetime import datetime, timezone
from pathlib import Path

TOOLS_JSON = Path("data/tools.json")
TODAY = datetime.now(timezone.utc).strftime("%Y-%m-%d")


def main():
    if not TOOLS_JSON.exists():
        print("data/tools.json not found.")
        return

    db = json.loads(TOOLS_JSON.read_text(encoding="utf-8"))
    tools = db.get("tools", [])
    healthy = 0
    quarantined = 0

    for tool in tools:
        slug = tool.get("slug")
        html_path = Path("tools") / slug / "index.html"
        if html_path.exists() and html_path.stat().st_size > 1000:
            tool["status"] = "active"
            tool["verified"] = True
            healthy += 1
        else:
            tool["status"] = "quarantined"
            tool["verified"] = False
            quarantined += 1
        tool["last_checked"] = TODAY

    db["updated_at"] = TODAY
    TOOLS_JSON.write_text(json.dumps(db, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Health Check Complete: {healthy} active, {quarantined} quarantined.")


if __name__ == "__main__":
    main()
