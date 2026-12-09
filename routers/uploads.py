"""Photo uploads (report photos and profile pictures).

Photos go to Appwrite Storage when it is configured. Otherwise, or whenever
Appwrite refuses or cannot be reached, they are kept in the database (table
stored_photos) and served from /api/photos/{id}, so uploads never depend on
external storage.
"""

import io
import logging
import uuid
from typing import Optional
from uuid import UUID

import httpx
from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession

from config import get_settings
from database import get_session
from models import StoredPhoto, User
from utils.security import get_current_user, require_roles

logger = logging.getLogger(__name__)

router = APIRouter()

UPLOAD_ROLES = {"cell_leader", "senior_cell_leader", "fellowship_pastor", "zonal_admin", "system_admin"}
CHUNK = 64 * 1024
# Photos kept in the database are scaled to fit this box and re-encoded.
STORED_MAX_SIDE = 1600
STORED_JPEG_QUALITY = 80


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


def _shrink(content: bytes, mime: str) -> tuple:
    """Scale a photo down for database storage. Returns (bytes, mime).

    Images Pillow can't read (e.g. HEIC) are kept as they are.
    """
    try:
        from PIL import Image, ImageOps

        with Image.open(io.BytesIO(content)) as im:
            im = ImageOps.exif_transpose(im)
            if im.mode not in ("RGB", "L"):
                im = im.convert("RGB")
            im.thumbnail((STORED_MAX_SIDE, STORED_MAX_SIDE))
            out = io.BytesIO()
            im.save(out, format="JPEG", quality=STORED_JPEG_QUALITY, optimize=True)
            smaller = out.getvalue()
        return (smaller, "image/jpeg") if len(smaller) < len(content) else (content, mime)
    except Exception:
        logger.warning("Could not re-encode an uploaded %s; storing it unchanged", mime)
        return content, mime


def _public_base(request: Request) -> str:
    return (get_settings().public_api_url or str(request.base_url)).rstrip("/")


class StorageUnavailable(Exception):
    """Appwrite refused or could not be reached."""


async def _store_in_appwrite(content: bytes, mime: str, ext: str) -> dict:
    s = get_settings()
    endpoint = s.appwrite_endpoint.rstrip("/")
    file_id = uuid.uuid4().hex
    try:
        async with httpx.AsyncClient(timeout=60) as client:
            response = await client.post(
                f"{endpoint}/storage/buckets/{s.appwrite_bucket_id}/files",
                headers={"X-Appwrite-Project": s.appwrite_project_id, "X-Appwrite-Key": s.appwrite_api_key},
                # A dict, so httpx sends multipart form fields. (A list is
                # taken as raw content, which AsyncClient refuses to send.)
                data={"fileId": file_id, "permissions[]": ['read("any")']},
                files={"file": (f"{file_id}.{ext}", content, mime)},
            )
    except httpx.HTTPError as exc:
        raise StorageUnavailable(f"request failed: {exc!r}") from exc
    if response.status_code >= 400:
        raise StorageUnavailable(f"rejected: {response.status_code} {response.text[:300]}")
    return {
        "file_id": file_id,
        "url": f"{endpoint}/storage/buckets/{s.appwrite_bucket_id}/files/{file_id}/view"
               f"?project={s.appwrite_project_id}",
    }


async def _store_in_database(session: AsyncSession, request: Request, user: User,
                             content: bytes, mime: str) -> dict:
    content, mime = _shrink(content, mime)
    photo = StoredPhoto(owner_id=user.id, content_type=mime, data=content, size_bytes=len(content))
    session.add(photo)
    await session.commit()
    return {"file_id": str(photo.id), "url": f"{_public_base(request)}/api/photos/{photo.id}"}


@router.post("/uploads/report-photo")
@router.post("/uploads/photo")
async def upload_photo(
    request: Request,
    file: UploadFile = File(...),
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Upload a photo and return its URL. Any signed-in user may upload their
    profile picture; report photos come from the roles that submit reports."""
    if request.url.path.endswith("/report-photo"):
        require_roles(current_user, UPLOAD_ROLES)
    settings = get_settings()

    content = await _read_limited(file, settings.max_upload_bytes)
    detected = sniff_image_type(content[:16])
    if not detected:
        raise HTTPException(status_code=415, detail="Only JPEG, PNG, WebP or HEIC images are allowed")
    mime, ext = detected

    if settings.appwrite_configured:
        try:
            return await _store_in_appwrite(content, mime, ext)
        except StorageUnavailable as exc:
            # A report must never be stuck on outside storage: keep the photo
            # in the database instead, as when Appwrite is not configured.
            logger.error("Appwrite unavailable (%s); storing the photo in the database", exc)
    return await _store_in_database(session, request, current_user, content, mime)


@router.get("/photos/{photo_id}")
async def get_photo(photo_id: UUID, session: AsyncSession = Depends(get_session)):
    """Serve a stored photo. Ids are random UUIDs, so links are unguessable,
    the same model as the public Appwrite bucket this replaces."""
    photo = await session.get(StoredPhoto, photo_id)
    if not photo:
        raise HTTPException(status_code=404, detail="Photo not found")
    return Response(
        content=photo.data,
        media_type=photo.content_type,
        headers={"Cache-Control": "public, max-age=31536000, immutable"},
    )


async def load_photo_bytes(session: AsyncSession, url: str) -> Optional[bytes]:
    """Fetch a report photo's bytes (for the PDF). None if unavailable."""
    marker = "/api/photos/"
    if marker in url:
        try:
            photo_id = UUID(url.split(marker, 1)[1].split("?", 1)[0].strip("/"))
        except ValueError:
            return None
        photo = await session.get(StoredPhoto, photo_id)
        return photo.data if photo else None
    # Only fetch from our own storage: report URLs come from users, and the
    # server must not be steered into requesting arbitrary addresses.
    endpoint = (get_settings().appwrite_endpoint or "").rstrip("/")
    if not endpoint or not url.startswith(endpoint + "/"):
        return None
    try:
        async with httpx.AsyncClient(timeout=10, follow_redirects=True) as client:
            response = await client.get(url)
        return response.content if response.status_code == 200 else None
    except httpx.HTTPError:
        return None
