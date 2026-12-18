from __future__ import annotations

import bleach
import markdown

ALLOWED_TAGS = {
    "p", "br", "hr", "strong", "em", "code", "pre", "blockquote",
    "ul", "ol", "li", "h1", "h2", "h3", "h4",
}


def vulnerable_markdown(content: str) -> str:
    """Intentionally unsafe: raw HTML and active Markdown images survive."""
    return markdown.markdown(content, output_format="html5")


def secure_markdown(content: str) -> str:
    """Render Markdown, then remove active HTML, images, links, and attributes."""
    rendered = markdown.markdown(content, output_format="html5")
    return bleach.clean(
        rendered,
        tags=ALLOWED_TAGS,
        attributes={},
        protocols=set(),
        strip=True,
        strip_comments=True,
    )
