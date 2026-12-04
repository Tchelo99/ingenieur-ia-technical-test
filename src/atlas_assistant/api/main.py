"""FastAPI layer. Thin: all logic lives in the package. OpenAPI docs at /docs."""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException

from atlas_assistant import __version__
from atlas_assistant.config import get_settings
from atlas_assistant.generation import assistant
from atlas_assistant.ingestion import indexer
from atlas_assistant.schemas import AskRequest, AskResponse

logger = logging.getLogger("atlas_assistant.api")


@asynccontextmanager
async def lifespan(_: FastAPI):
    if get_settings().auto_ingest:
        try:
            count = indexer.ensure_indexed()
            logger.info("Corpus indexed: %s points", count)
        except NotImplementedError:
            logger.warning("Ingestion not implemented yet, skipping auto-ingest")
        except Exception:
            logger.exception("Auto-ingest failed; the API starts anyway, run `make ingest`")
    yield


app = FastAPI(
    title="Atlas Santé Essentielle — assistant contractuel",
    description="Répond uniquement à partir des conditions générales et de l'avenant, "
    "cite ses sources et refuse quand les documents ne couvrent pas la question.",
    version=__version__,
    lifespan=lifespan,
)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "version": __version__}


@app.post("/ask", response_model=AskResponse)
def ask(request: AskRequest) -> AskResponse:
    try:
        return assistant.answer(request.question, request.history)
    except NotImplementedError as exc:
        raise HTTPException(status_code=501, detail="Pipeline not implemented yet") from exc


@app.post("/ingest")
def ingest(recreate: bool = False) -> dict[str, int]:
    try:
        return {"points": indexer.ensure_indexed(recreate=recreate)}
    except NotImplementedError as exc:
        raise HTTPException(status_code=501, detail="Ingestion not implemented yet") from exc
