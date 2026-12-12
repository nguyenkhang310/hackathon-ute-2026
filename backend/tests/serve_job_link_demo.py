"""Serve the built web and existing API with one local Job URL fixture."""

import json
from html import escape
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit

import httpx
import uvicorn
from fastapi.staticfiles import StaticFiles

from app import main
from app.modules.job_scam import posting_page

DEMO_PORT = 8012


def run() -> None:
    tests_dir = Path(__file__).resolve().parent
    dist = tests_dir.parents[1] / "frontend" / "web" / "dist"
    if not (dist / "index.html").is_file():
        raise SystemExit("Build web first with npm run build in frontend/web.")

    fixture_path = tests_dir / "fixtures" / "job-link-demo.json"
    fixture = json.loads(fixture_path.read_text(encoding="utf-8"))
    fixture_url = fixture["url"]
    if not (urlsplit(fixture_url).hostname or "").endswith(".invalid"):
        raise SystemExit("The Job URL fixture must use a reserved .invalid hostname.")
    paragraphs = "".join(f"<p>{escape(paragraph)}</p>" for paragraph in fixture["paragraphs"])
    html = (
        '<html><head><meta charset="utf-8"></head><body><main><article>'
        f'<h1>{escape(fixture["title"])}</h1>{paragraphs}</article></main></body></html>'
    ).encode()
    read_posting = posting_page.read_posting

    async def read_demo_posting(url: str, remaining_seconds: float) -> posting_page.PostingPage:
        if url == fixture_url:
            return posting_page.extract_posting(html, httpx.URL(url))
        return await read_posting(url, remaining_seconds)

    demo_origins = main.ORIGINS | {f"http://127.0.0.1:{DEMO_PORT}", f"http://localhost:{DEMO_PORT}"}
    with patch.object(posting_page, "read_posting", read_demo_posting):
        with patch.object(main, "ORIGINS", demo_origins):
            app = main.create_app(settings={})
        app.mount("/", StaticFiles(directory=dist, html=True))
        uvicorn.run(app, host="127.0.0.1", port=DEMO_PORT, access_log=False)


if __name__ == "__main__":
    run()
