"""Serve the packaged demo on loopback, without a hosting account."""

import sys
from pathlib import Path

import uvicorn
from fastapi.staticfiles import StaticFiles


def main():
    if len(sys.argv) != 2:
        raise SystemExit("Pass the output directory from deploy/package.ps1")
    stage = Path(sys.argv[1]).resolve()
    if not all((stage / file).is_file() for file in ("public/index.html", "api/index.py", "backend/main.py")):
        raise SystemExit("Expected a complete Store Intelligence package")

    sys.path.insert(0, str(stage / "api"))
    from index import app

    app.mount("/", StaticFiles(directory=stage / "public", html=True))
    uvicorn.run(app, host="127.0.0.1", port=8000)


if __name__ == "__main__":
    main()
