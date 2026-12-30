# Deploying the TTSD K–5 Public Audit Website (`docs/`)

This `docs/` directory is a **100% static, zero-CDN website** (no external CSS/JS/font requests, no build step required). Every map, simulator, street lookup, figure, report, and CSV/JSON dataset works identically over `https://` static hosts and offline `file://` browsers.

## 1. Local Preview

- **Direct Offline File Access (`file://`):** Open `docs/index.html` directly in Chrome, Firefox, or Safari.
- **Local Static HTTP Server:**
  ```bash
  python3 -m http.server 8000 --directory docs
  ```
  Then open [http://localhost:8000/](http://localhost:8000/).
- **1-File Email / Offline Sharing:** Send `docs/workbench.html` as a single self-contained HTML attachment containing the 5-tab interactive dashboard.

## 2. GitHub Pages

1. Commit and push the repository (including `docs/` and `docs/.nojekyll`) to GitHub.
2. Open **Repository Settings → Pages**.
3. Under **Build and deployment**, set **Source** to **Deploy from a branch**.
4. Select your branch (e.g., `main`) and folder **`/docs`**, then click **Save**.
5. `docs/.nojekyll` ensures GitHub Pages serves `assets/`, `figures/`, `reports/`, and `data/` cleanly without Jekyll filtering.

## 3. Cloudflare Workers & Pages

- **Cloudflare Workers (Static Assets via `wrangler.jsonc`, serving `https://savealbertarider.com`):**
  1. Preview locally with Wrangler:
     ```bash
     wrangler dev
     ```
  2. Authenticate once and deploy (`docs/.assetsignore` excludes `.nojekyll`, `DEPLOY.md`, and `.DS_Store`):
     ```bash
     wrangler login
     wrangler deploy
     ```
  3. Custom domain routing is declared in `wrangler.jsonc` (`savealbertarider.com` with `custom_domain: true` and `workers_dev: false`).
- **Cloudflare Pages (Git Integration, unauthenticated static hosting):**
  1. Connect the repository in **Cloudflare Workers & Pages → Create → Pages**.
  2. Set **Build command** to *(blank / none)* and **Build output directory** to `docs`.
  3. Deploy — all assets are already pre-built in `docs/`.

## 4. Netlify

- **Git Deploy:** Set **Base directory** *(blank)*, **Build command** *(blank)*, and **Publish directory** to `docs`.
- **Drag-and-Drop:** Drag the `docs/` folder directly onto Netlify Drop.

## 5. Regenerating `docs/` After Data Updates

```bash
uv run python -m ttsd_forecast.pipeline_v5 --skip-fetch
uv run pytest tests/test_v5_website.py -v
```
