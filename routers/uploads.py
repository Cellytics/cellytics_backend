import logging
import uuid
from typing import Optional

import httpx
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile

from config import get_settings
from models import User
from utils.security import get_current_user, require_roles

logger = logging.getLogger(__name__)

router = APIRouter()

UPLOAD_ROLES = {"cell_leader", "senior_cell_leader", "fellowship_pastor", "zonal_admin", "system_admin"}
CHUNK = 64 * 1024


def sniff_image_type(head: bytes) -> Optional[tuple]:
    """Identify an image from its first bytes. Returns (mime, extension)."""
    if head.startswith(b"\xff\xd8\xff"):
        return "image/jpeg", "jpg"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png", "png"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "image/webp", "webp"
    if head[4:8] == b"ftyp" and head[8:12] in (b"heic", b"heix", b"mif1", b"msf1", b"heim", b"heis"):
        return "image/heic", "heic"
    return None


async def _read_limited(file: UploadFile, max_bytes: int) -> bytes:
    chunks, size = [], 0
    while True:
        chunk = await file.read(CHUNK)
        if not chunk:
            break
        size += len(chunk)
        if size > max_bytes:
            raise HTTPException(
                status_code=413, detail=f"Image must be {max_bytes // (1024 * 1024)}MB or smaller"
            )
        chunks.append(chunk)
    return b"".join(chunks)


@router.post("/uploads/report-photo")
async def upload_report_photo(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
):
    """Upload a report photo to Appwrite Storage and return its view URL.

    Files get a random, unguessable id. The bucket must allow public reads so
    dashboards can display photos by URL.
    """
    require_roles(current_user, UPLOAD_ROLES)
    settings = get_settings()

    endpoint = (settings.appwrite_endpoint or "").rstrip("/")
    project_id = settings.appwrite_project_id
    api_key = settings.appwrite_api_key
    bucket_id = settings.appwrite_bucket_id
    if not all([endpoint, project_id, api_key, bucket_id]):
        logger.error("Photo upload attempted but Appwrite is not configured")
        raise HTTPException(status_code=503, detail="Photo uploads are not available right now")

    content = await _read_limited(file, settings.max_upload_bytes)
    detected = sniff_image_type(content[:16])
    if not detected:
        raise HTTPException(status_code=415, detail="Only JPEG, PNG, WebP or HEIC images are allowed")
    mime, ext = detected

    file_id = uuid.uuid4().hex
    try:
        async with httpx.AsyncClient(timeout=60) as client:
            response = await client.post(
                f"{endpoint}/storage/buckets/{bucket_id}/files",
                headers={"X-Appwrite-Project": project_id, "X-Appwrite-Key": api_key},
                data=[("fileId", file_id), ("permissions[]", 'read("any")')],
                files={"file": (f"{file_id}.{ext}", content, mime)},
            )
    except httpx.HTTPError:
        logger.exception("Appwrite upload request failed")
        raise HTTPException(status_code=502, detail="Photo upload failed. Please try again.")

    if response.status_code >= 400:
        logger.error("Appwrite upload rejected: %s %s", response.status_code, response.text[:500])
        raise HTTPException(status_code=502, detail="Photo upload failed. Please try again.")

    return {
        "file_id": file_id,
        "url": f"{endpoint}/storage/buckets/{bucket_id}/files/{file_id}/view?project={project_id}",
    }
