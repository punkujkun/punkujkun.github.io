#!/usr/bin/env python3
"""Zero-dependency Python static site generator for Pankaj Ojha's portfolio."""

from __future__ import annotations

import argparse
from datetime import date
import html
import json
from pathlib import Path
import re
import shutil
from typing import Any
from urllib.parse import unquote, urljoin, urlparse


ROOT_DIR = Path(__file__).resolve().parent
DEFAULT_DATA_PATH = ROOT_DIR / "data" / "portfolio.json"
DEFAULT_TEMPLATE_PATH = ROOT_DIR / "src" / "templates" / "index.html"
DEFAULT_404_TEMPLATE_PATH = ROOT_DIR / "src" / "templates" / "404.html"
DEFAULT_STYLES_PATH = ROOT_DIR / "src" / "styles.css"
DEFAULT_IMAGES_DIR = ROOT_DIR / "src" / "images"
DEFAULT_FILES_DIR = ROOT_DIR / "src" / "files"
DEFAULT_OUTPUT_DIR = ROOT_DIR / "dist"
PROTECTED_OUTPUT_DIRS = (
    ROOT_DIR / "src",
    ROOT_DIR / "data",
    ROOT_DIR / "tests",
    ROOT_DIR / ".git",
    ROOT_DIR / ".github",
)

PLACEHOLDER_PATTERN = re.compile(r"\{\{([a-z0-9_]+)\}\}")
SAFE_URL_SCHEMES = {"http", "https"}
HANDLE_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
EMAIL_PATTERN = re.compile(r"^[^@\s<>?/\\]+@[^@\s<>?/\\]+\.[^@\s<>?/\\]+$")
MONTH_PATTERN = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
YEARS_TOKEN = "{yearsExperience}"


def esc(value: Any) -> str:
    """Escape plain text values for safe HTML text and attribute interpolation."""
    return html.escape(str(value), quote=True)


def safe_url(raw_url: str, *, allow_mailto: bool = False) -> str:
    """Validate URL schemes, hosts, and relative paths before rendering links."""
    if not isinstance(raw_url, str):
        raise TypeError(f"Expected string URL, got {type(raw_url).__name__}")
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in raw_url):
        raise ValueError(f"Control characters are not allowed in URL {raw_url!r}")
    if "\\" in raw_url:
        raise ValueError(f"Backslashes are not allowed in URL {raw_url!r}")

    url = raw_url.strip()
    if not url:
        return ""
    if url.startswith("#"):
        if any(ch.isspace() for ch in url):
            raise ValueError(f"Whitespace is not allowed in anchor {raw_url!r}")
        return url

    parsed = urlparse(url)
    if parsed.scheme:
        scheme = parsed.scheme.lower()
        allowed = SAFE_URL_SCHEMES | ({"mailto"} if allow_mailto else set())
        if scheme not in allowed:
            raise ValueError(f"Unsupported URL scheme in {raw_url!r}")
        if scheme in SAFE_URL_SCHEMES and (not parsed.netloc or not parsed.hostname):
            raise ValueError(f"URL {raw_url!r} must include a valid host")
        if scheme == "mailto" and (
            parsed.query
            or parsed.params
            or parsed.fragment
            or not EMAIL_PATTERN.fullmatch(parsed.path)
        ):
            raise ValueError(f"Invalid mailto address in {raw_url!r}")
        return url

    decoded = unquote(url)
    if url.startswith("//") or decoded.startswith("//") or "\\" in decoded:
        raise ValueError(f"Unsafe relative URL {raw_url!r}")
    if any(part == ".." for part in Path(decoded).parts):
        raise ValueError(f"Path traversal is not allowed in URL {raw_url!r}")
    return url


def require_keys(mapping: dict[str, Any], keys: list[str], context: str) -> None:
    """Validate that required structure keys exist in a mapping."""
    if not isinstance(mapping, dict):
        raise ValueError(f"Expected object for {context}")
    missing = [key for key in keys if key not in mapping]
    if missing:
        raise ValueError(f"Missing required keys in {context}: {', '.join(missing)}")


def require_str_field(
    mapping: dict[str, Any],
    key: str,
    context: str,
    *,
    allow_empty: bool = False,
) -> str:
    """Validate a string field in a mapping and return its value."""
    value = mapping.get(key)
    if not isinstance(value, str):
        raise ValueError(f"Expected string for {context}.{key}")
    if not allow_empty and not value.strip():
        raise ValueError(f"Expected non-empty string for {context}.{key}")
    return value


def require_str_list(mapping: dict[str, Any], key: str, context: str) -> None:
    """Validate that mapping[key] is a list of non-empty strings."""
    items = mapping.get(key)
    if not isinstance(items, list) or not items:
        raise ValueError(f"Expected non-empty list for {context}.{key}")
    if not all(isinstance(item, str) and item.strip() for item in items):
        raise ValueError(f"Expected non-empty strings in {context}.{key}")


def validate_handle(raw_handle: Any, context: str) -> None:
    """Validate optional social username slugs cleanly without URL separators."""
    if raw_handle is None:
        return
    if not isinstance(raw_handle, str):
        raise ValueError(f"Expected string for {context}")
    handle = raw_handle.strip()
    if handle and (".." in handle or not HANDLE_PATTERN.fullmatch(handle)):
        raise ValueError(f"Invalid handle format in {context}: {raw_handle!r}")


def years_of_experience(career_start: str, today: date | None = None) -> int:
    """Return whole years elapsed since a YYYY-MM career start month."""
    start_year, start_month = (int(part) for part in career_start.split("-"))
    today = today or date.today()
    months = (today.year - start_year) * 12 + today.month - start_month
    return max(months // 12, 0)


def fill_site_tokens(text: str, site: dict[str, Any], today: date | None = None) -> str:
    """Replace {yearsExperience} with e.g. '3+' computed from site.careerStart."""
    if YEARS_TOKEN not in text:
        return text
    return text.replace(YEARS_TOKEN, f"{years_of_experience(site['careerStart'], today)}+")


def validate_portfolio_data(data: dict[str, Any]) -> None:
    """Perform structural and format validation of portfolio JSON input before rendering."""
    require_keys(data, ["site", "heroMetrics", "about", "experiences", "projects"], "root")

    site = data["site"]
    site_required = ["name", "initials", "role", "headlineRole", "location", "email", "heroSummary"]
    require_keys(site, site_required, "site")
    for field in site_required:
        require_str_field(site, field, "site")
    if not EMAIL_PATTERN.fullmatch(site["email"].strip()):
        raise ValueError(f"Invalid email address in site.email: {site['email']!r}")
    validate_handle(site.get("gitHubUsername"), "site.gitHubUsername")
    validate_handle(site.get("linkedInUsername"), "site.linkedInUsername")
    for opt_url in ("siteUrl", "resumeUrl"):
        if opt_url in site and site[opt_url] is not None:
            safe_url(require_str_field(site, opt_url, "site", allow_empty=True))
    if "careerStart" in site and not MONTH_PATTERN.fullmatch(str(site["careerStart"])):
        raise ValueError(f"Expected YYYY-MM for site.careerStart: {site['careerStart']!r}")
    for field in ("heroSummary", "metaDescription"):
        if YEARS_TOKEN in (site.get(field) or "") and "careerStart" not in site:
            raise ValueError(f"site.{field} uses {YEARS_TOKEN} but site.careerStart is missing")

    if not isinstance(data["heroMetrics"], list):
        raise ValueError("Expected list for heroMetrics")
    for idx, metric in enumerate(data["heroMetrics"]):
        require_keys(metric, ["value", "label"], f"heroMetrics[{idx}]")
        require_str_field(metric, "value", f"heroMetrics[{idx}]")
        require_str_field(metric, "label", f"heroMetrics[{idx}]")

    about = data["about"]
    require_keys(about, ["summary", "detail", "skillGroups", "education"], "about")
    require_str_field(about, "summary", "about")
    require_str_field(about, "detail", "about")
    if not isinstance(about["skillGroups"], list):
        raise ValueError("Expected list for about.skillGroups")
    for idx, group in enumerate(about["skillGroups"]):
        require_keys(group, ["category", "items"], f"about.skillGroups[{idx}]")
        require_str_field(group, "category", f"about.skillGroups[{idx}]")
        require_str_list(group, "items", f"about.skillGroups[{idx}]")

    education = about["education"]
    require_keys(education, ["institution", "degree", "period", "location"], "about.education")
    for field in ("institution", "degree", "period", "location"):
        require_str_field(education, field, "about.education")

    certs = about.get("certifications") or []
    if not isinstance(certs, list):
        raise ValueError("Expected list for about.certifications")
    for idx, cert in enumerate(certs):
        require_keys(cert, ["name"], f"about.certifications[{idx}]")
        require_str_field(cert, "name", f"about.certifications[{idx}]")
        if cert.get("url"):
            safe_url(require_str_field(cert, "url", f"about.certifications[{idx}]"))

    if not isinstance(data["experiences"], list):
        raise ValueError("Expected list for experiences")
    for idx, exp in enumerate(data["experiences"]):
        ctx = f"experiences[{idx}]"
        require_keys(exp, ["company", "role", "period", "location", "engagements"], ctx)
        for field in ("company", "role", "period", "location"):
            require_str_field(exp, field, ctx)
        if not isinstance(exp["engagements"], list) or not exp["engagements"]:
            raise ValueError(f"Expected non-empty list for {ctx}.engagements")
        for eng_idx, eng in enumerate(exp["engagements"]):
            eng_ctx = f"{ctx}.engagements[{eng_idx}]"
            require_keys(eng, ["techStack", "highlights"], eng_ctx)
            require_str_list(eng, "techStack", eng_ctx)
            require_str_list(eng, "highlights", eng_ctx)
            if eng.get("pipelineFlow"):
                require_str_list(eng, "pipelineFlow", eng_ctx)

    if not isinstance(data["projects"], list):
        raise ValueError("Expected list for projects")
    for idx, project in enumerate(data["projects"]):
        ctx = f"projects[{idx}]"
        require_keys(project, ["badge", "title", "highlights", "techStack"], ctx)
        require_str_field(project, "badge", ctx)
        require_str_field(project, "title", ctx)
        require_str_list(project, "highlights", ctx)
        require_str_list(project, "techStack", ctx)
        if project.get("url"):
            safe_url(require_str_field(project, "url", ctx))
        if project.get("pipelineFlow"):
            require_str_list(project, "pipelineFlow", ctx)


def validate_output_dir(output_dir: Path) -> Path:
    """Prevent recursive cleanup from targeting the repository root, parents, or source directories."""
    resolved = output_dir.resolve()
    if resolved == ROOT_DIR or ROOT_DIR.is_relative_to(resolved):
        raise ValueError(f"Refusing unsafe output directory {resolved}")
    for protected in PROTECTED_OUTPUT_DIRS:
        protected_resolved = protected.resolve()
        if (
            resolved == protected_resolved
            or resolved.is_relative_to(protected_resolved)
            or protected_resolved.is_relative_to(resolved)
        ):
            raise ValueError(f"Refusing protected output directory {resolved}")
    return resolved


def render_tag_list(items: list[str], *, muted: bool = False) -> str:
    """Render an unordered list of skill or technology stack badges."""
    tag_class = "tag tag-muted" if muted else "tag"
    li_items = "\n".join(f'          <li class="{tag_class}">{esc(item)}</li>' for item in items)
    return f'        <ul class="tag-list">\n{li_items}\n        </ul>'


def render_bullet_list(items: list[str]) -> str:
    """Render a bulleted highlight list cleanly."""
    li_items = "\n".join(f"          <li>{esc(item)}</li>" for item in items)
    return f'        <ul class="bullet-list">\n{li_items}\n        </ul>'


def render_pipeline_flow(steps: list[str], summary_label: str = "Pipeline Architecture") -> str:
    """Render a zero-JS collapsible native HTML pipeline diagram from flow stages."""
    if not steps:
        return ""
    step_nodes = "\n".join(
        f'            <li class="flow-item"><span class="flow-node">{esc(step)}</span></li>'
        for step in steps
    )
    return (
        '        <details class="flow-details">\n'
        f'          <summary class="flow-summary">{esc(summary_label)}</summary>\n'
        f'          <ol class="flow-steps" aria-label="{esc(summary_label)}">\n'
        f"{step_nodes}\n"
        "          </ol>\n"
        "        </details>"
    )


def render_header(site: dict[str, Any]) -> str:
    """Render sticky top navigation header with a zero-JS light/dark theme switch."""
    return (
        '      <header class="site-header">\n'
        '        <nav class="header-inner" aria-label="Primary navigation">\n'
        '          <a class="brand-mark" href="#home">\n'
        f'            <span class="brand-badge" aria-hidden="true">{esc(site["initials"])}</span>\n'
        f'            <span>{esc(site["name"])}</span>\n'
        "          </a>\n"
        '          <div class="nav-links">\n'
        '            <a href="#home">Home</a>\n'
        '            <a href="#about">About</a>\n'
        '            <a href="#experience">Experience</a>\n'
        '            <a href="#portfolio">Projects</a>\n'
        '            <a href="#footer">Contact</a>\n'
        "          </div>\n"
        '          <label for="theme-toggle" class="theme-toggle-btn" title="Switch color theme">\n'
        '            <svg class="theme-icon theme-icon-sun" viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">\n'
        '              <circle cx="12" cy="12" r="4"></circle>\n'
        '              <path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M4.93 19.07l1.41-1.41M17.66 6.34l1.41-1.41"></path>\n'
        "            </svg>\n"
        '            <svg class="theme-icon theme-icon-moon" viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">\n'
        '              <path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"></path>\n'
        "            </svg>\n"
        '            <span class="sr-only">Switch to </span>\n'
        '            <span class="theme-label-light">Light</span>\n'
        '            <span class="theme-label-dark">Dark</span>\n'
        '            <span class="sr-only"> theme</span>\n'
        "          </label>\n"
        "        </nav>\n"
        "      </header>"
    )


def render_hero(site: dict[str, Any], metrics: list[dict[str, Any]]) -> str:
    """Render hero introduction, CTAs, and headline metrics grid."""
    email_href = esc(safe_url(f"mailto:{site['email']}", allow_mailto=True))
    resume_url = safe_url(site.get("resumeUrl", ""))
    resume_cta = (
        f'\n          <a class="btn btn-secondary" href="{esc(resume_url)}" '
        'target="_blank" rel="noopener noreferrer">Download Resume</a>'
        if resume_url
        else ""
    )

    metric_cards = "\n".join(
        (
            '          <div class="metric-card">\n'
            f'            <span class="metric-value">{esc(m["value"])}</span>\n'
            f'            <span class="metric-label">{esc(m["label"])}</span>\n'
            "          </div>"
        )
        for m in metrics
    )

    return (
        '      <section id="home" class="hero-section">\n'
        '        <div class="hero-grid-overlay" aria-hidden="true"></div>\n'
        '        <div class="hero-content">\n'
        '          <div class="hero-pill">\n'
        '            <span class="hero-dot" aria-hidden="true"></span>\n'
        f'            <span>{esc(site["role"])} · {esc(site["location"])}</span>\n'
        "          </div>\n"
        f'          <h1 class="hero-title">{esc(site["name"])}</h1>\n'
        f'          <p class="hero-role">{esc(site["headlineRole"])}</p>\n'
        f'          <p class="hero-summary">{esc(fill_site_tokens(site["heroSummary"], site))}</p>\n'
        '          <div class="hero-actions">\n'
        '            <a class="btn btn-primary" href="#experience">View Experience</a>\n'
        '            <a class="btn btn-secondary" href="#portfolio">Explore Projects</a>\n'
        f'            <a class="btn btn-secondary" href="{email_href}">Contact Me</a>'
        f"{resume_cta}\n"
        "          </div>\n"
        '          <div class="hero-metrics">\n'
        f"{metric_cards}\n"
        "          </div>\n"
        "        </div>\n"
        '        <a class="scroll-indicator" href="#about" aria-label="Scroll to About section">\n'
        '          <img src="images/down-arrow.svg" alt="" width="36" height="36" />\n'
        "        </a>\n"
        "      </section>"
    )


def render_about(about: dict[str, Any]) -> str:
    """Render About summary, technical skills matrix, education, and optional certifications."""
    skill_groups_html = "\n".join(
        (
            '          <div class="skill-group">\n'
            f'            <h3 class="skill-group-title">{esc(group["category"])}</h3>\n'
            f'{render_tag_list(group["items"])}\n'
            "          </div>"
        )
        for group in about["skillGroups"]
    )

    education = about["education"]
    certifications = about.get("certifications") or []
    certs_html = ""
    if certifications:
        cert_items = []
        for cert in certifications:
            cert_url = safe_url(cert.get("url", ""))
            name_html = (
                f'<a href="{esc(cert_url)}" target="_blank" rel="noopener noreferrer">{esc(cert["name"])}</a>'
                if cert_url
                else esc(cert["name"])
            )
            meta_parts = [p for p in (cert.get("issuer", ""), cert.get("year", "")) if p]
            meta_suffix = f' <span class="cert-meta">({esc(" · ".join(meta_parts))})</span>' if meta_parts else ""
            cert_items.append(f"            <li>{name_html}{meta_suffix}</li>")
        certs_html = (
            '\n          <div class="card certifications-card">\n'
            '            <span class="section-eyebrow">Certifications</span>\n'
            '            <ul class="bullet-list">\n'
            + "\n".join(cert_items)
            + "\n            </ul>\n"
            "          </div>"
        )

    return (
        '      <section class="section section-alt" id="about">\n'
        '        <div class="section-inner">\n'
        '          <div class="section-header">\n'
        '            <span class="section-eyebrow">About</span>\n'
        '            <h2 class="section-title">Background &amp; Technical Stack</h2>\n'
        "          </div>\n\n"
        '          <div class="card">\n'
        f'            <p class="about-copy">{esc(about["summary"])}</p>\n'
        f'            <p class="about-copy">{esc(about["detail"])}</p>\n'
        '            <div class="skills-grid">\n'
        f"{skill_groups_html}\n"
        "            </div>\n"
        "          </div>\n\n"
        '          <div class="card education-card">\n'
        "            <div>\n"
        '              <span class="section-eyebrow">Education</span>\n'
        f'              <h3 class="education-institution">{esc(education["institution"])}</h3>\n'
        f'              <p class="education-degree">{esc(education["degree"])}</p>\n'
        "            </div>\n"
        '            <div class="education-meta">\n'
        f'              <div>{esc(education["period"])}</div>\n'
        f'              <div>{esc(education["location"])}</div>\n'
        "            </div>\n"
        f"          </div>{certs_html}\n"
        "        </div>\n"
        "      </section>"
    )


def render_engagement(engagement: dict[str, Any], *, boxed: bool) -> str:
    """Render either a client engagement box or a single-role highlight block."""
    title_html = f'            <h4 class="engagement-title">{esc(engagement["title"])}</h4>\n' if engagement.get("title") else ""
    body = (
        f"{title_html}"
        f'{render_bullet_list(engagement["highlights"])}\n'
        f'{render_pipeline_flow(engagement.get("pipelineFlow", []), "Pipeline Architecture")}\n'
        f'{render_tag_list(engagement["techStack"], muted=True)}'
    )
    wrapper_class = ' class="engagement-box"' if boxed else ""
    return f"          <div{wrapper_class}>\n{body}\n          </div>"


def render_experience(experiences: list[dict[str, Any]]) -> str:
    """Render professional experience timeline cards."""
    cards: list[str] = []
    for exp in experiences:
        engagements = exp["engagements"]
        multi = len(engagements) > 1
        rendered_engagements = "\n".join(render_engagement(eng, boxed=multi) for eng in engagements)
        engagements_block = (
            f'        <div class="client-engagements">\n{rendered_engagements}\n        </div>'
            if multi
            else rendered_engagements
        )
        cards.append(
            '          <article class="card experience-card">\n'
            '            <div class="experience-header">\n'
            "              <div>\n"
            f'                <h3 class="experience-role">{esc(exp["role"])}</h3>\n'
            f'                <p class="experience-company">{esc(exp["company"])}</p>\n'
            "              </div>\n"
            '              <div class="experience-meta">\n'
            f'                <div>{esc(exp["period"])}</div>\n'
            f'                <div>{esc(exp["location"])}</div>\n'
            "              </div>\n"
            "            </div>\n"
            f"{engagements_block}\n"
            "          </article>"
        )

    return (
        '      <section class="section" id="experience">\n'
        '        <div class="section-inner">\n'
        '          <div class="section-header">\n'
        '            <span class="section-eyebrow">Experience</span>\n'
        '            <h2 class="section-title">Professional Experience</h2>\n'
        '            <p class="section-subtitle">\n'
        "              Production ETL pipelines, cloud migrations, and backend engineering across healthcare,\n"
        "              retail, and enterprise software.\n"
        "            </p>\n"
        "          </div>\n\n"
        '          <div class="timeline">\n'
        + "\n".join(cards)
        + "\n          </div>\n"
        "        </div>\n"
        "      </section>"
    )


def render_projects(site: dict[str, Any], projects: list[dict[str, Any]]) -> str:
    """Render featured AI, engineering, and research project cards."""
    cards: list[str] = []
    for project in projects:
        project_url = safe_url(project.get("url", ""))
        title_inner = (
            f'<a href="{esc(project_url)}" target="_blank" rel="noopener noreferrer">{esc(project["title"])}</a>'
            if project_url
            else esc(project["title"])
        )
        action_link = (
            f'\n              <a class="project-link" href="{esc(project_url)}" '
            'target="_blank" rel="noopener noreferrer">View Project / Publication &rarr;</a>'
            if project_url
            else ""
        )
        cards.append(
            '          <article class="card project-card">\n'
            "            <div>\n"
            f'              <span class="project-badge">{esc(project["badge"])}</span>\n'
            f'              <h3 class="project-title">{title_inner}</h3>\n'
            f'{render_bullet_list(project["highlights"])}\n'
            f'{render_pipeline_flow(project.get("pipelineFlow", []), "System Flow")}\n'
            "            </div>\n"
            '            <div class="project-footer">\n'
            f'{render_tag_list(project["techStack"], muted=True)}'
            f"{action_link}\n"
            "            </div>\n"
            "          </article>"
        )

    github_username = site.get("gitHubUsername", "").strip()
    github_cta = (
        '          <div class="projects-cta">\n'
        '            <a\n'
        '              class="btn btn-secondary"\n'
        f'              href="{esc(safe_url(f"https://github.com/{github_username}"))}"\n'
        '              target="_blank"\n'
        '              rel="noopener noreferrer"\n'
        "            >\n"
        "              View More on GitHub\n"
        "            </a>\n"
        "          </div>"
        if github_username
        else ""
    )

    return (
        '      <section class="section section-alt" id="portfolio">\n'
        '        <div class="section-inner">\n'
        '          <div class="section-header">\n'
        '            <span class="section-eyebrow">Projects</span>\n'
        '            <h2 class="section-title">Featured Engineering &amp; AI Work</h2>\n'
        '            <p class="section-subtitle">\n'
        "              Selected personal and research projects spanning enterprise RAG/NL2SQL systems and\n"
        "              published computer vision work.\n"
        "            </p>\n"
        "          </div>\n\n"
        '          <div class="projects-grid">\n'
        + "\n".join(cards)
        + "\n          </div>\n\n"
        f"{github_cta}\n"
        "        </div>\n"
        "      </section>"
    )


def render_footer(site: dict[str, Any]) -> str:
    """Render footer contact links and social profiles."""
    email = site.get("email", "").strip()
    github_username = site.get("gitHubUsername", "").strip()
    linkedin_username = site.get("linkedInUsername", "").strip()
    name = site["name"]
    location = site["location"]

    social_items: list[str] = []
    if email:
        social_items.append(
            f'            <a class="social-link" href="{esc(safe_url(f"mailto:{email}", allow_mailto=True))}" '
            f'aria-label="Email {esc(name)}">\n'
            '              <img src="images/socials/envelope.svg" alt="" class="social-icon" width="22" height="22" />\n'
            "            </a>"
        )
    if github_username:
        social_items.append(
            f'            <a class="social-link" href="{esc(safe_url(f"https://github.com/{github_username}"))}" '
            f'target="_blank" rel="noopener noreferrer" aria-label="{esc(name)} on GitHub">\n'
            '              <img src="images/socials/github.svg" alt="" class="social-icon" width="22" height="22" />\n'
            "            </a>"
        )
    if linkedin_username:
        social_items.append(
            f'            <a class="social-link" href="{esc(safe_url(f"https://www.linkedin.com/in/{linkedin_username}/"))}" '
            f'target="_blank" rel="noopener noreferrer" aria-label="{esc(name)} on LinkedIn">\n'
            '              <img src="images/socials/linkedin.svg" alt="" class="social-icon" width="22" height="22" />\n'
            "            </a>"
        )

    email_html = (
        f'<a href="{esc(safe_url(f"mailto:{email}", allow_mailto=True))}">{esc(email)}</a>'
        if email
        else ""
    )

    return (
        '      <footer id="footer" class="site-footer">\n'
        '        <div class="footer-inner">\n'
        '          <h2 class="footer-title">Get in Touch</h2>\n'
        '          <p class="footer-copy">\n'
        f"            Based in {esc(location)}. Feel free to reach out at {email_html} or connect on GitHub and LinkedIn.\n"
        "          </p>\n"
        '          <div class="social-links">\n'
        + "\n".join(social_items)
        + "\n          </div>\n"
        f'          <p class="footer-meta">&copy; {esc(name)} · {esc(location)}</p>\n'
        "        </div>\n"
        "      </footer>"
    )


def render_social_image_tags(site: dict[str, Any], canonical: str, *, include_og_image: bool) -> str:
    """Render OpenGraph and Twitter image card tags when a PNG preview image exists."""
    if not include_og_image:
        return '    <meta name="twitter:card" content="summary" />'

    image_url = urljoin(canonical, "images/og-preview.png") if canonical else "images/og-preview.png"
    image_alt = f"{site['name']} — {site['headlineRole']}"
    return (
        f'    <meta property="og:image" content="{esc(image_url)}" />\n'
        '    <meta property="og:image:width" content="1200" />\n'
        '    <meta property="og:image:height" content="630" />\n'
        f'    <meta property="og:image:alt" content="{esc(image_alt)}" />\n'
        '    <meta name="twitter:card" content="summary_large_image" />\n'
        f'    <meta name="twitter:image" content="{esc(image_url)}" />'
    )


def apply_template(template_text: str, context: dict[str, str]) -> str:
    """Substitute single-pass {{placeholder}} markers using validated context values."""

    def replace_marker(match: re.Match[str]) -> str:
        key = match.group(1)
        if key not in context:
            raise KeyError(f"Unknown template placeholder {{{{{key}}}}}")
        return context[key]

    return PLACEHOLDER_PATTERN.sub(replace_marker, template_text)


def render_document(
    template_text: str,
    data: dict[str, Any],
    *,
    include_og_image: bool = True,
) -> str:
    """Assemble the complete static index.html document from structured data and template."""
    validate_portfolio_data(data)
    site = data["site"]
    canonical = safe_url(site.get("siteUrl", ""))
    canonical_tags = (
        f'    <link rel="canonical" href="{esc(canonical)}" />\n'
        f'    <meta property="og:url" content="{esc(canonical)}" />'
        if canonical
        else ""
    )

    context = {
        "page_title": esc(site.get("pageTitle") or f"{site['name']} | {site['role']}"),
        "meta_description": esc(
            fill_site_tokens(site.get("metaDescription") or site["heroSummary"], site)
        ),
        "canonical_tags": canonical_tags,
        "social_image_tags": render_social_image_tags(
            site, canonical, include_og_image=include_og_image
        ),
        "header_html": render_header(site),
        "hero_html": render_hero(site, data["heroMetrics"]),
        "about_html": render_about(data["about"]),
        "experience_html": render_experience(data["experiences"]),
        "projects_html": render_projects(site, data["projects"]),
        "footer_html": render_footer(site),
    }
    return apply_template(template_text, context)


def resolve_site_base_path(site_url: str) -> str:
    """Return normalized trailing-slash base path (e.g. '/' or '/portfolio/') for 404 assets."""
    if not site_url:
        return "/"
    path = urlparse(site_url).path or "/"
    if not path.startswith("/"):
        path = f"/{path}"
    return path if path.endswith("/") else f"{path}/"


def render_404_document(template_text: str, data: dict[str, Any]) -> str:
    """Render the static 404 error page for GitHub Pages."""
    site = data["site"]
    context = {
        "site_name": esc(site["name"]),
        "base_path": esc(resolve_site_base_path(safe_url(site.get("siteUrl", "")))),
    }
    return apply_template(template_text, context)


def build_robots_txt(site_url: str) -> str:
    """Generate robots.txt pointing crawlers to sitemap.xml when siteUrl is configured."""
    lines = ["User-agent: *", "Allow: /"]
    if site_url:
        lines.append(f"Sitemap: {urljoin(site_url, 'sitemap.xml')}")
    return "\n".join(lines) + "\n"


def build_sitemap_xml(site_url: str, *, build_date: str | None = None) -> str:
    """Generate sitemap.xml for the deployed site URL."""
    lastmod = build_date or date.today().isoformat()
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        "  <url>\n"
        f"    <loc>{esc(site_url)}</loc>\n"
        f"    <lastmod>{esc(lastmod)}</lastmod>\n"
        "  </url>\n"
        "</urlset>\n"
    )


def build_site(
    *,
    data_path: Path = DEFAULT_DATA_PATH,
    template_path: Path = DEFAULT_TEMPLATE_PATH,
    error_template_path: Path = DEFAULT_404_TEMPLATE_PATH,
    styles_path: Path = DEFAULT_STYLES_PATH,
    images_dir: Path = DEFAULT_IMAGES_DIR,
    files_dir: Path = DEFAULT_FILES_DIR,
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    build_date: str | None = None,
) -> Path:
    """Build static portfolio assets cleanly into output_dir."""
    safe_output_dir = validate_output_dir(output_dir)
    data = json.loads(data_path.read_text(encoding="utf-8"))
    template_text = template_path.read_text(encoding="utf-8")
    has_og_image = (images_dir / "og-preview.png").is_file()
    rendered_html = render_document(template_text, data, include_og_image=has_og_image)

    if safe_output_dir.exists():
        shutil.rmtree(safe_output_dir)
    safe_output_dir.mkdir(parents=True, exist_ok=True)

    (safe_output_dir / "index.html").write_text(rendered_html, encoding="utf-8")
    (safe_output_dir / ".nojekyll").write_text("", encoding="utf-8")
    shutil.copy2(styles_path, safe_output_dir / "styles.css")

    if error_template_path.is_file():
        error_html = render_404_document(error_template_path.read_text(encoding="utf-8"), data)
        (safe_output_dir / "404.html").write_text(error_html, encoding="utf-8")

    site_url = safe_url(data["site"].get("siteUrl", ""))
    (safe_output_dir / "robots.txt").write_text(build_robots_txt(site_url), encoding="utf-8")
    if site_url:
        (safe_output_dir / "sitemap.xml").write_text(
            build_sitemap_xml(site_url, build_date=build_date), encoding="utf-8"
        )

    if images_dir.exists():
        shutil.copytree(images_dir, safe_output_dir / "images")
    if files_dir.exists():
        shutil.copytree(files_dir, safe_output_dir / "files")

    return safe_output_dir


def parse_args() -> argparse.Namespace:
    """Parse CLI arguments for building the portfolio."""
    parser = argparse.ArgumentParser(description="Build static portfolio HTML and assets.")
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help="Destination directory for built static files (default: ./dist).",
    )
    return parser.parse_args()


def main() -> int:
    """Entry point for CLI execution."""
    args = parse_args()
    out = build_site(output_dir=args.output.resolve())
    print(f"Built static portfolio into {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
