"""
Upload du fichier Excel vers Google Drive via l'API v3.
Utilise OAuth 2.0 avec un fichier credentials.json local.

Comportement : cherche un fichier existant portant le même nom dans le
dossier « Veille Emploi ». S'il existe → mise à jour du contenu.
Sinon → création d'un nouveau fichier.
Résultat : un seul fichier sur Drive, mis à jour chaque jour.
"""

import logging
import os

from dotenv import load_dotenv

from utils import BASE_DIR

load_dotenv()

logger = logging.getLogger("job_scraper.drive")

SCOPES = ["https://www.googleapis.com/auth/drive.file"]


def _resolve_path(env_var: str, default_filename: str) -> str:
    raw = os.getenv(env_var, default_filename)
    return raw if os.path.isabs(raw) else os.path.join(BASE_DIR, raw)


CREDENTIALS_FILE = _resolve_path("GOOGLE_CREDENTIALS_FILE", "credentials.json")
TOKEN_FILE = _resolve_path("GOOGLE_TOKEN_FILE", "token.json")
DRIVE_FOLDER_NAME = "Veille Emploi"
DRIVE_FILE_NAME = "veille_emploi.xlsx"


def _authenticate():
    """Authentifie l'utilisateur via OAuth 2.0 et renvoie le service Drive."""
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from googleapiclient.discovery import build

    creds = None

    if os.path.exists(TOKEN_FILE):
        creds = Credentials.from_authorized_user_file(TOKEN_FILE, SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not os.path.exists(CREDENTIALS_FILE):
                logger.error(
                    "Fichier %s introuvable. Consultez le README pour "
                    "configurer l'accès Google Drive.", CREDENTIALS_FILE,
                )
                raise FileNotFoundError(
                    f"Fichier {CREDENTIALS_FILE} introuvable. "
                    "Créez-le depuis la console Google Cloud."
                )
            flow = InstalledAppFlow.from_client_secrets_file(
                CREDENTIALS_FILE, SCOPES
            )
            creds = flow.run_local_server(port=0)

        with open(TOKEN_FILE, "w") as token:
            token.write(creds.to_json())

    service = build("drive", "v3", credentials=creds)
    return service


def _find_or_create_folder(service) -> str:
    """Cherche le dossier 'Veille Emploi' dans Drive, le crée si absent."""
    query = (
        f"name='{DRIVE_FOLDER_NAME}' and "
        "mimeType='application/vnd.google-apps.folder' and trashed=false"
    )
    results = service.files().list(
        q=query, spaces="drive", fields="files(id, name)"
    ).execute()

    folders = results.get("files", [])
    if folders:
        folder_id = folders[0]["id"]
        logger.info("Dossier Drive existant trouvé : %s", folder_id)
        return folder_id

    file_metadata = {
        "name": DRIVE_FOLDER_NAME,
        "mimeType": "application/vnd.google-apps.folder",
    }
    folder = service.files().create(
        body=file_metadata, fields="id"
    ).execute()
    folder_id = folder["id"]
    logger.info("Dossier Drive créé : %s", folder_id)
    return folder_id


def _find_existing_file(service, folder_id: str) -> str | None:
    """Cherche un fichier existant dans le dossier Drive."""
    query = (
        f"name='{DRIVE_FILE_NAME}' and "
        f"'{folder_id}' in parents and trashed=false"
    )
    results = service.files().list(
        q=query, spaces="drive", fields="files(id, name)"
    ).execute()
    files = results.get("files", [])
    if files:
        return files[0]["id"]
    return None


def _set_viewer_permission(service, file_id: str) -> None:
    """Met le fichier en mode 'Viewer' pour toute personne avec le lien."""
    permission = {"type": "anyone", "role": "reader"}
    service.permissions().create(
        fileId=file_id, body=permission, fields="id"
    ).execute()


def upload_to_drive(filepath: str) -> str | None:
    """
    Upload le fichier Excel vers Google Drive.

    - Si un fichier « veille_emploi.xlsx » existe déjà → mise à jour
    - Sinon → création + permission « Viewer anyone with link »

    Retourne l'URL de partage ou None si l'upload échoue.
    """
    try:
        from googleapiclient.http import MediaFileUpload

        service = _authenticate()
        folder_id = _find_or_create_folder(service)

        media = MediaFileUpload(
            filepath,
            mimetype="application/vnd.openxmlformats-officedocument"
                     ".spreadsheetml.sheet",
            resumable=True,
        )

        existing_id = _find_existing_file(service, folder_id)

        if existing_id:
            uploaded = service.files().update(
                fileId=existing_id,
                media_body=media,
                fields="id, webViewLink",
            ).execute()
            logger.info(
                "Fichier Drive mis à jour (même lien) : %s",
                uploaded.get("webViewLink", existing_id),
            )
        else:
            file_metadata = {
                "name": DRIVE_FILE_NAME,
                "parents": [folder_id],
            }
            uploaded = service.files().create(
                body=file_metadata,
                media_body=media,
                fields="id, webViewLink",
            ).execute()
            _set_viewer_permission(service, uploaded["id"])
            logger.info(
                "Nouveau fichier créé sur Drive : %s",
                uploaded.get("webViewLink", uploaded["id"]),
            )

        file_id = uploaded["id"]
        share_url = uploaded.get(
            "webViewLink",
            f"https://drive.google.com/file/d/{file_id}/view?usp=sharing",
        )
        return share_url

    except FileNotFoundError:
        logger.warning(
            "Credentials Google Drive non configurées. "
            "L'upload est ignoré."
        )
        return None
    except Exception as exc:
        logger.error("Erreur upload Google Drive : %s", exc, exc_info=True)
        return None
