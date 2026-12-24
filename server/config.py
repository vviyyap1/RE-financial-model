"""Settings, read from the environment and an optional .env file."""

import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXCEL_PORT = 8011  # Also in excel-addin/manifest.xml.
EFFORT_LEVELS = ("low", "medium", "high", "xhigh", "max")


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    skills_dir: Path
    models_dir: Path
    web_dist: Path
    auth: str = "plan"
    model: str = "claude-opus-5-6"
    effort: str = "high"
    port: int = 8010

    @property
    def workspaces_dir(self) -> Path:
        return self.data_dir / "workspaces"

    @property
    def certs_dir(self) -> Path:
        return self.data_dir / "certs"


def _read_env_file(path: Path) -> None:
    """Load KEY=value lines. Variables that are already set win."""
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        key, sep, value = line.strip().partition("=")
        if sep and not key.startswith("#"):
            os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


def load_settings(root: Path = ROOT) -> Settings:
    _read_env_file(root / ".env")
    auth = os.environ.get("AGENT_AUTH", "plan")
    if auth not in ("plan", "api_key"):
        raise SystemExit(f"AGENT_AUTH must be 'plan' or 'api_key', not {auth!r}.")
    if auth == "api_key" and not os.environ.get("ANTHROPIC_API_KEY"):
        raise SystemExit("AGENT_AUTH=api_key needs ANTHROPIC_API_KEY to be set.")
    if auth == "plan":
        # These outrank the plan sign-in, and would bill an API account instead.
        for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN"):
            os.environ.pop(name, None)
    effort = os.environ.get("AGENT_EFFORT", "high")
    if effort not in EFFORT_LEVELS:
        raise SystemExit(f"AGENT_EFFORT must be one of {', '.join(EFFORT_LEVELS)}, not {effort!r}.")
    return Settings(
        data_dir=root / "data",
        skills_dir=root / "skills",
        models_dir=root / "excel-model",
        web_dist=root / "web" / "dist",
        auth=auth,
        model=os.environ.get("AGENT_MODEL", "claude-opus-5-6"),
        effort=effort,
        port=int(os.environ.get("PORT", "8010")),
    )
