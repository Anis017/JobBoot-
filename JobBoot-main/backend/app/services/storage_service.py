"""
Stockage des CV uploadés : S3/MinIO si S3_BUCKET est configuré, disque local sinon.

Le chemin stocké dans CandidateProfile.cv_path vaut soit un chemin local
(legacy/dev), soit une URI s3://<bucket>/<clé> — les deux sont lisibles via
read_cv_bytes(), ce qui permet de migrer sans toucher aux anciennes données.
"""

import logging
import os
import re
import uuid

from app.settings import get_settings

logger = logging.getLogger("jobboot.storage")


def _s3_client():
    import boto3

    settings = get_settings()
    return boto3.client(
        "s3",
        endpoint_url=settings.s3_endpoint_url or None,
        region_name=settings.s3_region or None,
    )


def _safe_filename(filename: str) -> str:
    base = os.path.basename(filename or "cv.pdf")
    return re.sub(r"[^A-Za-z0-9._-]", "_", base) or "cv.pdf"


def save_cv(user_id: int, filename: str, content: bytes) -> str:
    """Enregistre le CV et retourne le chemin/URI à stocker en base."""
    settings = get_settings()
    unique = uuid.uuid4().hex[:12]
    safe_name = _safe_filename(filename)

    if settings.s3_bucket:
        key = f"users/{user_id}/{unique}_{safe_name}"
        _s3_client().put_object(
            Bucket=settings.s3_bucket,
            Key=key,
            Body=content,
            ContentType="application/pdf",
        )
        return f"s3://{settings.s3_bucket}/{key}"

    os.makedirs(settings.upload_dir, exist_ok=True)
    stored_path = os.path.join(settings.upload_dir, f"{user_id}_{unique}_{safe_name}")
    with open(stored_path, "wb") as fh:
        fh.write(content)
    return stored_path


def read_cv_bytes(stored_path: str) -> bytes | None:
    """Lit les octets d'un CV (URI s3:// ou chemin local). None si introuvable."""
    if not stored_path:
        return None
    if stored_path.startswith("s3://"):
        try:
            bucket, _, key = stored_path[5:].partition("/")
            obj = _s3_client().get_object(Bucket=bucket, Key=key)
            return obj["Body"].read()
        except Exception as exc:
            logger.warning("Lecture CV S3 échouée (%s): %s", stored_path, exc)
            return None
    if os.path.isfile(stored_path):
        with open(stored_path, "rb") as fh:
            return fh.read()
    return None


def delete_cv(stored_path: str) -> None:
    """Supprime un CV (ancien fichier après remplacement). Best-effort, ne lève jamais."""
    if not stored_path:
        return
    try:
        if stored_path.startswith("s3://"):
            bucket, _, key = stored_path[5:].partition("/")
            _s3_client().delete_object(Bucket=bucket, Key=key)
        elif os.path.isfile(stored_path):
            os.remove(stored_path)
    except Exception as exc:
        logger.warning("Suppression CV échouée (%s): %s", stored_path, exc)
