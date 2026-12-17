import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

DATA_DIR = os.path.join(BASE_DIR, "data")

ARQUIVO_BANCO = os.path.join(DATA_DIR, "database.json")

FOTO_PADRAO = "static/images/default-avatar.svg"

UPLOAD_FOLDER = os.path.join(
    BASE_DIR,
    "static",
    "uploads"
)

UPLOAD_EVOLUCAO_FOLDER = os.path.join(
    UPLOAD_FOLDER,
    "evolucao"
)

EXTENSOES_PERMITIDAS = (
    "jpg",
    "jpeg",
    "png",
    "webp"
)

MAX_CONTENT_LENGTH = 2 * 1024 * 1024
