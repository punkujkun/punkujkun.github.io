"""Unit, HTML structure, accessibility, security, and contrast tests."""

import copy
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import tempfile
import unittest

import build

VOID_ELEMENTS = {"meta", "link", "img", "input", "br", "hr"}


class _HtmlInspector(HTMLParser):
    """Strict HTML tag, heading-hierarchy, label, image, and attribute checker."""

    def __init__(self) -> None:
        super().__init__()
        self.stack: list[tuple[str, tuple[int, int]]] = []
        self.ids: list[str] = []
        self.labels: list[str] = []
        self.imgs: list[dict[str, str | None]] = []
        self.headings: list[int] = []
        self.external_blank_missing_noopener: list[str] = []
        self.inline_style_count = 0
        self.errors: list[str] = []

    def _record_attrs(self, tag: str, d: dict[str, str | None]) -> None:
        if "id" in d and d["id"] is not None:
            self.ids.append(d["id"])
        if "style" in d:
            self.inline_style_count += 1
        if tag == "label" and d.get("for"):
            self.labels.append(d["for"] or "")
        if tag == "img":
            self.imgs.append(d)
        if tag == "a" and d.get("target") == "_blank":
            rel_tokens = set((d.get("rel") or "").split())
            if not {"noopener", "noreferrer"}.issubset(rel_tokens):
                self.external_blank_missing_noopener.append(d.get("href") or "")
        if len(tag) == 2 and tag.startswith("h") and tag[1] in "123456":
            self.headings.append(int(tag[1]))

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        d = dict(attrs)
        self._record_attrs(tag, d)
        if tag not in VOID_ELEMENTS:
            self.stack.append((tag, self.getpos()))

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._record_attrs(tag, dict(attrs))

    def handle_endtag(self, tag: str) -> None:
        if tag in VOID_ELEMENTS:
            self.errors.append(f"Unexpected closing tag </{tag}>")
            return
        if not self.stack or self.stack[-1][0] != tag:
            self.errors.append(f"Mismatched closing </{tag}> at {self.getpos()}")
        else:
            self.stack.pop()


def _relative_luminance(hex_color: str) -> float:
    channels = [int(hex_color[idx : idx + 2], 16) / 255 for idx in (1, 3, 5)]
    linear = [
        value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4
        for value in channels
    ]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def _contrast_ratio(fg_hex: str, bg_hex: str) -> float:
    l1, l2 = sorted((_relative_luminance(fg_hex), _relative_luminance(bg_hex)), reverse=True)
    return (l1 + 0.05) / (l2 + 0.05)


class PortfolioBuildTests(unittest.TestCase):
    """Verify static generation, asset wiring, escaping, accessibility, and contrast."""

    def test_build_creates_expected_static_site_with_zero_javascript(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            out_dir = build.build_site(output_dir=Path(tmpdir) / "dist", build_date="2026-12-07")

            for expected_file in (
                "index.html",
                "404.html",
                ".nojekyll",
                "styles.css",
                "robots.txt",
                "sitemap.xml",
                "images/favicon.svg",
                "images/og-preview.png",
                "images/down-arrow.svg",
                "images/socials/envelope.svg",
                "images/socials/github.svg",
                "images/socials/linkedin.svg",
            ):
                self.assertTrue((out_dir / expected_file).is_file(), f"Missing {expected_file}")

            html_text = (out_dir / "index.html").read_text(encoding="utf-8")
            error_html = (out_dir / "404.html").read_text(encoding="utf-8")
            robots_text = (out_dir / "robots.txt").read_text(encoding="utf-8")
            sitemap_text = (out_dir / "sitemap.xml").read_text(encoding="utf-8")
            css_text = (out_dir / "styles.css").read_text(encoding="utf-8")

            for doc_name, doc_text in (("index.html", html_text), ("404.html", error_html)):
                self.assertNotRegex(doc_text.lower(), r"<script\b", doc_name)
                self.assertNotRegex(doc_text.lower(), r"<noscript\b", doc_name)
                self.assertNotRegex(doc_text, r"\{\{[a-z0-9_]+\}\}", doc_name)

            for expected in (
                "Pankaj Ojha",
                "Elevance Health",
                "Walmart",
                "Nightstar Partners",
                "HighRadius",
                "LLM-Powered Enterprise Data Assistant",
                "Hand Posture to Text",
                "&copy; Pankaj Ojha · Kolkata, India",
                '<meta property="og:image" content="https://punkujkun.github.io/images/og-preview.png" />',
                '<meta name="twitter:card" content="summary_large_image" />',
            ):
                self.assertIn(expected, html_text)

            # Accessibility: skip-link first, checkbox label controls accessible name cleanly.
            self.assertRegex(
                html_text,
                r'(?s)class="skip-link".*<input[^>]*id="theme-toggle"[^>]*>.*<div class="site-shell">',
            )
            self.assertNotRegex(html_text, r'<input[^>]*id="theme-toggle"[^>]*aria-label=')
            self.assertIn('for="theme-toggle"', html_text)
            self.assertIn("Switch to ", html_text)

            # Security & SEO headers.
            self.assertIn(".theme-toggle-input:checked ~ .site-shell", css_text)
            self.assertIn("@media (prefers-color-scheme: light)", css_text)
            self.assertIn("@media print", css_text)
            self.assertIn('class="social-icon"', html_text)
            self.assertNotIn("socialIcon", html_text)
            self.assertNotIn("socialIcon", css_text)
            self.assertNotIn("button:focus-visible", css_text)
            self.assertNotIn("fonts.googleapis.com", html_text)
            self.assertNotIn("fonts.gstatic.com", html_text)
            self.assertIn('http-equiv="Content-Security-Policy"', html_text)
            self.assertIn("default-src 'none'; style-src 'self'", html_text)
            self.assertIn('name="referrer" content="strict-origin-when-cross-origin"', html_text)
            self.assertIn('<link rel="canonical" href="https://punkujkun.github.io/" />', html_text)
            self.assertIn("Sitemap: https://punkujkun.github.io/sitemap.xml", robots_text)
            self.assertIn("<loc>https://punkujkun.github.io/</loc>", sitemap_text)
            self.assertIn("<lastmod>2026-12-07</lastmod>", sitemap_text)
            self.assertIn('href="/styles.css"', error_html)
            self.assertIn('href="/"', error_html)

    def test_html_structure_heading_order_and_asset_links(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            out_dir = build.build_site(output_dir=Path(tmpdir) / "dist", build_date="2026-12-07")

            for doc_name in ("index.html", "404.html"):
                html_text = (out_dir / doc_name).read_text(encoding="utf-8")
                inspector = _HtmlInspector()
                inspector.feed(html_text)
                inspector.close()

                self.assertEqual(inspector.errors, [], doc_name)
                self.assertEqual(inspector.stack, [], doc_name)
                self.assertEqual(inspector.inline_style_count, 0, doc_name)
                self.assertEqual(inspector.external_blank_missing_noopener, [], doc_name)
                self.assertEqual(len(inspector.ids), len(set(inspector.ids)), doc_name)
                self.assertEqual(inspector.headings.count(1), 1, doc_name)

                for prev_h, next_h in zip(inspector.headings, inspector.headings[1:]):
                    self.assertLessEqual(
                        next_h - prev_h,
                        1,
                        f"Skipped heading level in {doc_name}: h{prev_h} -> h{next_h}",
                    )

                for target_id in inspector.labels:
                    self.assertIn(target_id, inspector.ids, doc_name)

                for img_attrs in inspector.imgs:
                    for req in ("alt", "width", "height"):
                        self.assertIn(req, img_attrs, f"Missing {req} in {doc_name}")

                ids_set = set(inspector.ids)
                for attr_val in re.findall(r'\b(?:href|src)="([^"]+)"', html_text):
                    if attr_val.startswith("#"):
                        self.assertIn(attr_val[1:], ids_set, f"Broken anchor {attr_val} in {doc_name}")
                    elif not attr_val.startswith(("http://", "https://", "mailto:")):
                        rel_path = attr_val.lstrip("/") or "index.html"
                        self.assertTrue(
                            (out_dir / rel_path).exists(),
                            f"Missing asset {attr_val} referenced in {doc_name}",
                        )

    def test_theme_css_variables_and_wcag_aa_contrast(self) -> None:
        css_text = build.DEFAULT_STYLES_PATH.read_text(encoding="utf-8")

        dark_match = re.search(r":root\s*\{([^}]+)\}", css_text)
        light_match = re.search(r"\.theme-toggle-input:checked ~ \.site-shell\s*\{([^}]+)\}", css_text)
        self.assertIsNotNone(dark_match)
        self.assertIsNotNone(light_match)

        dark_vars = dict(re.findall(r"(--[a-z0-9-]+)\s*:\s*([^;]+);", dark_match.group(1)))
        light_vars = dict(re.findall(r"(--[a-z0-9-]+)\s*:\s*([^;]+);", light_match.group(1)))
        self.assertEqual(set(dark_vars.keys()), set(light_vars.keys()))

        used_vars = set(re.findall(r"var\((--[a-z0-9-]+)\)", css_text))
        self.assertEqual(used_vars - set(dark_vars.keys()), set())
        self.assertEqual(set(dark_vars.keys()) - used_vars, set())

        for theme_name, theme_vars in (("dark", dark_vars), ("light", light_vars)):
            for bg_key in ("--bg-primary", "--bg-surface", "--bg-card"):
                bg_hex = theme_vars[bg_key]
                for fg_key in ("--text-primary", "--text-secondary", "--text-muted", "--accent"):
                    ratio = _contrast_ratio(theme_vars[fg_key], bg_hex)
                    self.assertGreaterEqual(
                        ratio,
                        4.5,
                        f"{theme_name} contrast fail: {fg_key} ({theme_vars[fg_key]}) on {bg_key} ({bg_hex}) = {ratio:.2f}",
                    )

    def test_html_escaping_and_unsafe_url_rejection(self) -> None:
        data = json.loads(build.DEFAULT_DATA_PATH.read_text(encoding="utf-8"))
        mutated = copy.deepcopy(data)
        mutated["site"]["role"] = 'Data <Engineer> & "Builder"'
        mutated["projects"][0]["highlights"][0] = "<script>alert(1)</script>"
        template = build.DEFAULT_TEMPLATE_PATH.read_text(encoding="utf-8")

        rendered = build.render_document(template, mutated)
        self.assertIn("Data &lt;Engineer&gt; &amp; &quot;Builder&quot;", rendered)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", rendered)
        self.assertNotIn("<script>alert(1)</script>", rendered)

        for bad_url in (
            "javascript:alert(1)",
            "java\nscript:alert(1)",
            "/\\evil.com",
            "foo\\bar",
            "https://",
            "files/%2e%2e/secret",
            "files/%5cevil",
            "#bad anchor",
            "mailto:user@example.com?subject=hi",
        ):
            with self.subTest(bad_url=bad_url):
                with self.assertRaises(ValueError):
                    build.safe_url(bad_url, allow_mailto=True)

        bad_url_data = copy.deepcopy(data)
        bad_url_data["projects"][0]["url"] = "javascript:alert(1)"
        with self.assertRaises(ValueError):
            build.render_document(template, bad_url_data)

        bad_email_data = copy.deepcopy(data)
        bad_email_data["site"]["email"] = "not-an-email"
        with self.assertRaises(ValueError):
            build.render_document(template, bad_email_data)

        bad_handle_data = copy.deepcopy(data)
        bad_handle_data["site"]["gitHubUsername"] = "punkujkun/../evil"
        with self.assertRaises(ValueError):
            build.render_document(template, bad_handle_data)

    def test_refuses_unsafe_output_directories(self) -> None:
        for unsafe_dir in (
            build.ROOT_DIR,
            build.ROOT_DIR.parent,
            build.ROOT_DIR / "src",
            build.ROOT_DIR / "data",
            build.ROOT_DIR / "tests",
        ):
            with self.subTest(unsafe_dir=unsafe_dir):
                with self.assertRaises(ValueError):
                    build.build_site(output_dir=unsafe_dir)

    def test_optional_resume_certifications_and_project_links_render(self) -> None:
        data = json.loads(build.DEFAULT_DATA_PATH.read_text(encoding="utf-8"))
        enhanced = copy.deepcopy(data)
        enhanced["site"]["resumeUrl"] = "files/resume.pdf"
        enhanced["about"]["certifications"] = [
            {
                "name": "Databricks Certified Data Engineer Associate",
                "issuer": "Databricks",
                "year": "2026",
                "url": "https://example.com/cert",
            }
        ]
        enhanced["projects"][0]["url"] = "https://github.com/punkujkun/rag-assistant"
        template = build.DEFAULT_TEMPLATE_PATH.read_text(encoding="utf-8")

        rendered = build.render_document(template, enhanced)
        self.assertIn('href="files/resume.pdf"', rendered)
        self.assertIn("Download Resume", rendered)
        self.assertIn("Databricks Certified Data Engineer Associate", rendered)
        self.assertIn("View Project / Publication &rarr;", rendered)


if __name__ == "__main__":
    unittest.main()
