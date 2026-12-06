# Pankaj Ojha — Data Engineer Portfolio

Static developer portfolio built with **zero JavaScript** using a dependency-free Python static site generator (`build.py`), structured JSON content (`data/portfolio.json`), pure HTML5 (`src/templates/index.html`), and CSS3 (`src/styles.css`), deployed to GitHub Pages.

- **Live Site:** <https://punkujkun.github.io/portfolio>

---

## Project Structure

```text
.
├── .github/workflows/
│   └── deploy.yml           # Builds, tests, and deploys dist/ to GitHub Pages
├── data/
│   └── portfolio.json       # Single source of truth for profile, experience, skills, and projects
├── src/
│   ├── images/              # Favicon and social SVG icons
│   ├── styles.css           # Dark/light theme toggle, responsive grid, pure-CSS pipeline flows
│   └── templates/
│       └── index.html       # Semantic HTML5 shell (no <script> tags)
├── tests/
│   └── test_build.py        # Build, asset-link, escaping, and zero-JS verification tests
└── build.py                 # Zero-dependency Python 3 static site generator -> dist/
```

---

## Local Development

Requires **Python 3.10+** (no third-party `pip` packages or Node.js required):

```bash
# Run verification tests
python3 -m unittest discover -s tests -v

# Build static files into dist/
python3 build.py

# Preview locally
python3 -m http.server 8000 --directory dist
```

Then open <http://localhost:8000> in your browser.

---

## Updating Content

Edit [`data/portfolio.json`](data/portfolio.json) and rebuild with `python3 build.py`:

- **Career timeline & client highlights:** Update `experiences` and `site.heroSummary`.
- **Certifications:** Add `{ "name": "...", "issuer": "...", "year": "...", "url": "..." }` objects to `about.certifications`.
- **Project / Publication URLs:** Populate `url` on items in `projects` to automatically render clickable titles and `"View Project / Publication"` links.
- **Resume PDF download button:** Place your PDF under `src/files/` (e.g., `src/files/pankaj_ojha_resume.pdf`) and set `"resumeUrl": "files/pankaj_ojha_resume.pdf"` in `data/portfolio.json` (`build.py` copies `src/files/` into `dist/files/` automatically).

---

## Deployment

Pushing to `main` triggers [`.github/workflows/deploy.yml`](.github/workflows/deploy.yml), which runs the unit test suite, builds `dist/`, and publishes the site via GitHub Pages.
In GitHub repository **Settings -> Pages**, ensure **Source** is set to **GitHub Actions**.
