"""Polyglothz translation service.

Entry point only: builds the application, wires the routers and the static UI, and
loads the translation engine once at boot. The work lives in the sibling modules:

    langs        language identifiers and the NLLB/ISO lookups
    langid       character-based language detection
    engines      model lifecycle and the translation dispatch
    schemas      request and response bodies
    security     API key gate
    routes_core  /translate, /detect-language, /languages, /health
    routes_speech /transcribe, /transcribe-translate, /speak
    routes_google Google v2/v3 compatibility layer
"""

import logging
import pathlib
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

try:  # package import (uvicorn api.main:app)
    from . import engines, routes_core, routes_google, routes_speech
    from .config import CORS_ORIGINS
    from .security import HEADER_NAME
except ImportError:  # script import (uvicorn main:app from inside api/)
    import engines  # type: ignore
    import routes_core  # type: ignore
    import routes_google  # type: ignore
    import routes_speech  # type: ignore
    from config import CORS_ORIGINS  # type: ignore
    from security import HEADER_NAME  # type: ignore

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

STATIC_DIR = pathlib.Path(__file__).resolve().parent / "static"
UI_READY = (STATIC_DIR / "index.html").is_file()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Load the engine once and keep it for the process lifetime.

    With a local snapshot present the loader runs with ``local_files_only=True``,
    so an offline machine never reaches for the network.
    """
    engines.load_engines(app.state)
    logger.info("API Key authentication enabled, header '%s'", HEADER_NAME)
    yield
    # The model is freed by the OS on exit; nothing to unwind here.


def create_app() -> FastAPI:
    application = FastAPI(
        title="Polyglothz Translation API",
        description=(
            "Offline translation, speech recognition and speech synthesis for "
            "face-to-face conversation. Also answers the Google Cloud Translation "
            "v2 and v3 request shapes."
        ),
        version="1.0.0",
        lifespan=lifespan,
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # One static HTML file, no CDN and no build step, so the page keeps working
    # with the network unplugged.
    if not UI_READY:  # pragma: no cover - the file ships with the repo
        logger.warning("UI assets missing at %s, /ui will not be served", STATIC_DIR)

    @application.get("/ui", include_in_schema=False)
    async def ui_entry():
        """Bare /ui lands on the page without the trailing-slash redirect dance."""
        if not UI_READY:
            raise HTTPException(status_code=404, detail="UI assets are not installed.")
        return RedirectResponse(url="/ui/")

    if UI_READY:
        application.mount("/ui", StaticFiles(directory=str(STATIC_DIR), html=True), name="ui")

    application.include_router(routes_core.router)
    application.include_router(routes_speech.router)
    application.include_router(routes_google.router)
    return application


app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("api.main:app", host="0.0.0.0", port=8000, reload=True)
