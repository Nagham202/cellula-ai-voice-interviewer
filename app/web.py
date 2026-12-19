"""Shared templates with language context."""

from pathlib import Path

from fastapi.templating import Jinja2Templates

from app.i18n import locale_context

TEMPLATE_DIR = Path(__file__).parent.parent / "templates"
templates = Jinja2Templates(
    directory=TEMPLATE_DIR,
    context_processors=[locale_context],
)
