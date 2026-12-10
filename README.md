# PulseTools — Autonomous Multi-Tool Platform Starter

## Folder Structure
- `index.html`: Main hub with search, category filter, pagination, theme switcher, and language switcher.
- `about.html`, `privacy.html`, `terms.html`, `contact.html`: Essential trust/legal pages.
- `data/tools.json`: Tool index used by the hub and related links.
- `data/analytics-summary.json`: Performance feedback metadata for trend selection.
- `tools/compound-growth-rule72/index.html`: Working sample SEO tool page.
- `scripts/auto_publisher.py`: Multi-country trend scanner + Gemini tool generator + Playwright verification gate.
- `scripts/health_check.py`: 5-day health checker with backup and safe archiving/rollback readiness.
- `.github/workflows/`: Automated GitHub Actions schedules.

## Quick Setup
1. Extract the ZIP into your project/repository folder.
2. Push to GitHub and connect the repo to **Cloudflare Pages**.
3. Add `GEMINI_API_KEY` in GitHub **Settings -> Secrets and variables -> Actions** (and optionally `SITE_URL` under Variables).
4. Trigger **Weekly Autonomous Tool Publisher** once from the **Actions** tab to verify the first automated publish.
