"""Serve only a compiled public Flutter asset directory; no backend/config files."""
from pathlib import Path
from fastapi import HTTPException
from fastapi.staticfiles import StaticFiles


class FrontendFiles(StaticFiles):
    async def get_response(self,path,scope):
        if any(p.startswith(".") for p in Path(path).parts) or path.startswith("api/"):
            raise HTTPException(404)
        if Path(path).suffix.lower() not in {".html",".js",".css",".json",".svg",".png",".jpg",".jpeg",".ico",".wasm",".ttf",".otf",".bin",""}:
            raise HTTPException(404)
        return await super().get_response(path,scope)


def mount_frontend(app,directory):
    directory = Path(directory).resolve()
    if not (directory / "index.html").is_file() or not (directory / "flutter_bootstrap.js").is_file():
        raise ValueError("CGO_V2_FRONTEND_BUILD must identify a compiled Flutter web directory")
    app.mount("/",FrontendFiles(directory=directory,html=True),name="frontend")
