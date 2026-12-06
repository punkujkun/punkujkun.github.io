# Pankaj Ojha — Data Engineer Portfolio

Personal portfolio website generated from structured JSON data using Python, HTML, and CSS, and deployed automatically to GitHub Pages.

- **Live Site:** <https://punkujkun.github.io>

---

## How It Works

1. **Content lives in [`data/portfolio.json`](data/portfolio.json):** Profile details, metrics, skills, work history, pipeline stage summaries, projects, and optional links are edited in one JSON file.
2. **Python builds the static site ([`build.py`](build.py)):** Using only the Python 3 standard library (no third-party `pip` packages or Node dependencies), `build.py` validates the JSON data, populates [`src/templates/index.html`](src/templates/index.html) and [`src/templates/404.html`](src/templates/404.html), copies [`src/styles.css`](src/styles.css) and static assets, generates `robots.txt` and `sitemap.xml`, and outputs the ready-to-host site into `dist/`.
3. **GitHub Actions publishes it ([`.github/workflows/deploy.yml`](.github/workflows/deploy.yml)):** Every push to `main` runs the automated tests in [`tests/test_build.py`](tests/test_build.py), builds `dist/`, and deploys the artifact to GitHub Pages.

---

## Project Structure

```text
.
├── .github/
│   ├── dependabot.yml       # Weekly dependency update PRs for pinned GitHub Actions
│   └── workflows/
│       └── deploy.yml       # Runs tests, builds dist/, and deploys to GitHub Pages
├── data/
│   └── portfolio.json       # All editable site content and section data
├── src/
│   ├── images/              # Favicon, OpenGraph PNG preview, and social SVG icons
│   ├── styles.css           # Dark/light theme variables, print styles, responsive layout
│   └── templates/
│       ├── 404.html         # Custom GitHub Pages not-found page template
│       └── index.html       # Main HTML document shell and metadata
├── tests/
│   └── test_build.py        # Build, HTML5, link, contrast, escaping, and security tests
└── build.py                 # Static site generator -> writes dist/ (gitignored)
```

---

## Running & Previewing Locally

Requires **Python 3.10+**:

```bash
# 1. Run build and validation tests
python3 -m unittest discover -s tests -v

# 2. Generate the static site in dist/
python3 build.py

# 3. Preview locally in your browser
python3 -m http.server 8000 --directory dist
```

Open <http://localhost:8000> to check layout, links, and the dark/light theme toggle before pushing.

---

## How to Update Things Later

For content updates, you only need to edit [`data/portfolio.json`](data/portfolio.json) and push to `main` (`dist/` is gitignored and built automatically during deployment):

* **Update bio, role, contact info, or headline stats:**
  * Edit `site` (`headlineRole`, `heroSummary`, `location`, `email`, `gitHubUsername`, `linkedInUsername`) and `heroMetrics`.
* **Update experience or add a new role / client:**
  * Add or edit entries in `experiences`. Multiple entries under `engagements` automatically render side-by-side inside the company card; optional `pipelineFlow` arrays render collapsible stage diagrams.
* **Add links to projects or publications:**
  * Set `"url": "https://..."` on an entry in `projects` to make its heading clickable and show a `"View Project / Publication"` link.
* **Add certifications:**
  * Add objects to `about.certifications` in the form `{ "name": "...", "issuer": "...", "year": "...", "url": "..." }`. Leave `url` empty if there is no credential link.
* **Add a downloadable Resume PDF:**
  * Create `src/files/` and save your PDF there (for example, `src/files/pankaj_ojha_resume.pdf`).
  * Set `"resumeUrl": "files/pankaj_ojha_resume.pdf"` under `site` in [`data/portfolio.json`](data/portfolio.json). `build.py` automatically copies `src/files/` into `dist/files/` and renders a **Download Resume** button in the hero section.
* **Change colors, print layout, or themes:**
  * Edit the CSS variables at the top of [`src/styles.css`](src/styles.css) under `:root`, `.theme-toggle-input:checked ~ .site-shell`, and `@media (prefers-color-scheme: light)`. Print styling lives in `@media print`.
* **Update social share preview image:**
  * Replace [`src/images/og-preview.png`](src/images/og-preview.png) (`1200×630` PNG) and rebuild.
* **Change metadata, CSP, or page `<head>` tags:**
  * Edit [`src/templates/index.html`](src/templates/index.html). *(Note: the page includes a strict `Content-Security-Policy` `<meta>` tag allowing only local `'self'` assets—if you ever intentionally add an external stylesheet, font CDN, or script, update that CSP tag too.)*

---

## Publishing & GitHub Settings

When pushing changes to `main`:

```bash
git add -A
git commit -m "Describe your update"
git push origin main
```

GitHub Actions automatically runs tests and updates <https://punkujkun.github.io>.

Repository configuration checklist (one-time setup):
* **Settings -> Pages -> Source:** `GitHub Actions`
* **Settings -> Environments -> `github-pages` -> Deployment branches and tags:** allow `main`
* You can also trigger a deployment manually without pushing code via **Actions -> Build and Deploy Portfolio to GitHub Pages -> Run workflow**.
