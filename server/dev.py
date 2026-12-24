"""The app object for uvicorn's live reload. See dev.sh."""

from .app import create_app
from .config import load_settings
from .layout import upgrade

settings = load_settings()
upgrade(settings)
app = create_app(settings)
