# Pankaj Ojha — Portfolio

Personal portfolio of a Data Engineer building production Spark ETL, multi-cloud data platforms (AWS, GCP, Azure), and RAG/NL2SQL systems. Live at <https://punkujkun.github.io>.

The site itself is a small, tested, zero-dependency Python static site generator: JSON content in, HTML/CSS out, deployed by GitHub Actions with no JavaScript shipped to the browser.

## How it works

Static portfolio generated from `data/portfolio.json` using Python 3.10+ (standard library only, no third-party packages), HTML, and CSS. `build.py` validates the JSON, renders `src/templates/index.html` and `src/templates/404.html`, copies `src/styles.css` and `src/images/` (plus `src/files/` if present), generates `robots.txt` and `sitemap.xml`, and outputs everything to `dist/`. Pushing to `main` runs `tests/test_build.py`, builds `dist/`, and deploys via GitHub Actions.

## Layout

```text
.github/
  dependabot.yml        # Weekly GitHub Actions version checks
  workflows/deploy.yml  # Test, build, and deploy dist/ to GitHub Pages
data/portfolio.json     # Site content, experience, projects, links
src/
  images/               # Favicon, og-preview.png, social SVGs
  styles.css            # Dark/light theme variables, responsive layout, print rules
  templates/            # index.html and 404.html shells
tests/test_build.py     # Validation, HTML, link, contrast, and build checks
build.py                # Static site generator -> dist/ (gitignored)
```

## Local commands

```bash
python3 -m unittest discover -s tests -v
python3 build.py
python3 -m http.server 8000 --directory dist   # preview at http://localhost:8000
```

## Updating content and styles

Edit `data/portfolio.json` and push to `main` (`dist/` is gitignored and rebuilt in CI):

- **Profile, stats, experience, projects:** Edit `site`, `heroMetrics`, `experiences` (multiple `engagements` render side-by-side; `pipelineFlow` renders collapsible stage diagrams), or `projects` (`url` turns the title into a link and adds a view link).
- **Years of experience:** Write `{yearsExperience}` in `site.heroSummary` or `site.metaDescription`; it renders as e.g. `3+`, computed from `site.careerStart` (`YYYY-MM`). The workflow rebuilds monthly so the number stays current.
- **Certifications:** Add `{ "name": "...", "issuer": "...", "year": "...", "url": "..." }` items to `about.certifications` (`url` can be `""`).
- **Resume PDF:** Put the PDF under `src/files/` (e.g. `src/files/resume.pdf`) and set `site.resumeUrl` to `"files/resume.pdf"`. `build.py` copies `src/files/` to `dist/files/` and adds a hero download button.
- **Colors, themes, print CSS:** Edit `:root`, `.theme-toggle-input:checked ~ .site-shell`, `@media (prefers-color-scheme: light)`, and `@media print` in `src/styles.css`.
- **Social card and head tags:** Replace `src/images/og-preview.png` (`1200x630` PNG) or edit `src/templates/index.html`. If you add external fonts, stylesheets, or scripts, update the `Content-Security-Policy` `<meta>` tag in `index.html` (currently locked to `'self'`).

## Deployment and GitHub settings

Push to `main` (or trigger **Actions -> Build and Deploy Portfolio to GitHub Pages -> Run workflow**).

One-time repo settings on GitHub:
- **Settings -> Pages -> Source:** `GitHub Actions`
- **Settings -> Environments -> `github-pages`:** allow `main` under deployment branches

### Dependabot cooldown

`.github/dependabot.yml` checks `github-actions` weekly and has a 7-day release cooldown commented out. Uncomment these lines if you want Dependabot to wait 7 days before opening non-security version-update PRs:

```yaml
    cooldown:
      default-days: 7
```
