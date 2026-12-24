"""Start the app: uv run python main.py"""

import uvicorn

from server.app import create_app
from server.config import load_settings
from server.layout import upgrade


def main() -> None:
    settings = load_settings()
    if not (settings.web_dist / "index.html").exists():
        print("The web interface is not built yet. Run ./dev.sh, or: cd web && npm install && npm run build")
    upgrade(settings)
    print(f"Open http://localhost:{settings.port}")
    # Loopback only: the agent can run commands on this computer.
    # Open event streams would otherwise hold up Ctrl+C.
    uvicorn.run(create_app(settings), host="127.0.0.1", port=settings.port, timeout_graceful_shutdown=2)


if __name__ == "__main__":
    main()
