from fastapi import APIRouter, BackgroundTasks, Depends
from pydantic import BaseModel
from agents.config import Settings, get_settings

router = APIRouter()


class JobManifest(BaseModel):
    job_id: str
    file_path: str
    source_identifier: str
    output_formats: list[str]


@router.get("/health")
async def health():
    return {"status": "ok", "service": "agents"}


@router.post("/analyze", status_code=202)
async def analyze(
    manifest: JobManifest,
    background_tasks: BackgroundTasks,
    settings: Settings = Depends(get_settings),
):
    """Phase 1 stub — posts a single scanner callback after 2 seconds. Replaced in Phase 4."""
    background_tasks.add_task(_stub_pipeline, manifest, settings)
    return {"job_id": manifest.job_id, "status": "queued"}


async def _stub_pipeline(manifest: JobManifest, settings: Settings) -> None:
    import httpx
    import asyncio
    await asyncio.sleep(2)
    callback_url = (
        f"http://backend:{settings.backend_port}/api/jobs/{manifest.job_id}/callback"
    )
    async with httpx.AsyncClient() as client:
        await client.post(
            callback_url,
            json={"node": "scanner", "status": "complete", "summary": "Stub: Phase 1 scaffold"},
            headers={"X-Callback-Secret": settings.internal_callback_secret},
        )
