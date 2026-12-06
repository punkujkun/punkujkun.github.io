"""Unit tests for the Python static portfolio generator."""

import copy
import json
from pathlib import Path
import re
import tempfile
import unittest

import build


class PortfolioBuildTests(unittest.TestCase):
    """Verify static generation, asset wiring, escaping, and zero-JS guarantees."""

    def test_build_creates_expected_static_site_with_zero_javascript(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            out_dir = build.build_site(output_dir=Path(tmpdir) / "dist", year=2026)

            index_path = out_dir / "index.html"
            self.assertTrue(index_path.is_file())
            self.assertTrue((out_dir / ".nojekyll").is_file())
            self.assertTrue((out_dir / "styles.css").is_file())
            self.assertTrue((out_dir / "images" / "favicon.svg").is_file())
            self.assertTrue((out_dir / "images" / "down-arrow.svg").is_file())
            self.assertTrue((out_dir / "images" / "socials" / "github.svg").is_file())

            html_text = index_path.read_text(encoding="utf-8")

            # Guarantee zero JavaScript tags or unresolved markers in output.
            self.assertNotRegex(html_text.lower(), r"<script\b")
            self.assertNotRegex(html_text.lower(), r"<noscript\b")
            self.assertNotRegex(html_text, r"\{\{[a-z0-9_]+\}\}")

            # Verify core portfolio content and copyright year.
            for expected in (
                "Pankaj Ojha",
                "Elevance Health",
                "Walmart",
                "Nightstar Partners",
                "HighRadius",
                "LLM-Powered Enterprise Data Assistant",
                "Hand Posture to Text",
                "&copy; 2026 Pankaj Ojha",
            ):
                self.assertIn(expected, html_text)

            # Verify skip-link comes first for keyboard navigation and theme toggle precedes .site-shell.
            self.assertRegex(
                html_text,
                r'(?s)class="skip-link".*<input[^>]*id="theme-toggle"[^>]*>.*<div class="site-shell">',
            )
            self.assertIn('for="theme-toggle"', html_text)
            css_text = (out_dir / "styles.css").read_text(encoding="utf-8")
            self.assertIn(".theme-toggle-input:checked ~ .site-shell", css_text)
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

            # Verify every local asset reference resolves and every #fragment ID exists.
            ids = set(re.findall(r'\bid="([^"]+)"', html_text))
            for attr_val in re.findall(r'\b(?:href|src)="([^"]+)"', html_text):
                if attr_val.startswith("#"):
                    self.assertIn(attr_val[1:], ids, f"Missing target for anchor {attr_val}")
                elif not attr_val.startswith(("http://", "https://", "mailto:")):
                    self.assertTrue(
                        (out_dir / attr_val).exists(),
                        f"Missing built asset for path {attr_val}",
                    )

    def test_html_escaping_and_unsafe_url_rejection(self) -> None:
        data = json.loads(build.DEFAULT_DATA_PATH.read_text(encoding="utf-8"))
        mutated = copy.deepcopy(data)
        mutated["site"]["role"] = 'Data <Engineer> & "Builder"'
        mutated["projects"][0]["highlights"][0] = "<script>alert(1)</script>"
        template = build.DEFAULT_TEMPLATE_PATH.read_text(encoding="utf-8")

        rendered = build.render_document(template, mutated, year=2026)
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
            build.render_document(template, bad_url_data, year=2026)

        bad_email_data = copy.deepcopy(data)
        bad_email_data["site"]["email"] = "not-an-email"
        with self.assertRaises(ValueError):
            build.render_document(template, bad_email_data, year=2026)

        bad_handle_data = copy.deepcopy(data)
        bad_handle_data["site"]["gitHubUsername"] = "punkujkun/../evil"
        with self.assertRaises(ValueError):
            build.render_document(template, bad_handle_data, year=2026)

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

        rendered = build.render_document(template, enhanced, year=2026)
        self.assertIn('href="files/resume.pdf"', rendered)
        self.assertIn("Download Resume", rendered)
        self.assertIn("Databricks Certified Data Engineer Associate", rendered)
        self.assertIn("View Project / Publication &rarr;", rendered)


if __name__ == "__main__":
    unittest.main()
