import os
import uuid

from flask import Flask
from flask_wtf.csrf import CSRFProtect
from werkzeug.utils import secure_filename
from dotenv import load_dotenv
from services.armazenamento_service import usar_vercel_blob, salvar_no_blob

from config.settings import (
    FOTO_PADRAO,
    UPLOAD_FOLDER,
    UPLOAD_EVOLUCAO_FOLDER,
    EXTENSOES_PERMITIDAS,
    MAX_CONTENT_LENGTH
)

from routes.public_routes import public_bp
from routes.auth_routes import criar_blueprint_auth
from routes.user_routes import criar_blueprint_user
from routes.admin_routes import criar_blueprint_admin


# ============================================================
# CONFIGURACOES
# ============================================================

load_dotenv()

app = Flask(
    __name__,
    static_folder=None if os.getenv("VERCEL") == "1" else "static"
)
app.secret_key = os.getenv("SECRET_KEY")

if not app.secret_key:
    raise RuntimeError(
        "Configure uma SECRET_KEY forte no arquivo .env"
    )

app.config["MAX_CONTENT_LENGTH"] = MAX_CONTENT_LENGTH

csrf = CSRFProtect(app)

if not usar_vercel_blob():
    os.makedirs(UPLOAD_FOLDER, exist_ok=True)
    os.makedirs(UPLOAD_EVOLUCAO_FOLDER, exist_ok=True)


# ============================================================
# VALIDACAO DE IMAGENS
# ============================================================

def validar_conteudo_imagem(arquivo, extensao):

    assinaturas = {
        "jpg": lambda dados: dados.startswith(b"\xff\xd8\xff"),
        "jpeg": lambda dados: dados.startswith(b"\xff\xd8\xff"),
        "png": lambda dados: dados.startswith(b"\x89PNG\r\n\x1a\n"),
        "webp": lambda dados: (
            dados.startswith(b"RIFF")
            and dados[8:12] == b"WEBP"
        )
    }

    arquivo.stream.seek(0)
    assinatura = arquivo.stream.read(12)
    arquivo.stream.seek(0)

    validar = assinaturas.get(extensao)

    if validar is None or not validar(assinatura):
        raise ValueError(
            "O conteúdo do arquivo não corresponde a uma imagem válida."
        )


# ============================================================
# SALVAR FOTO DE PERFIL
# ============================================================

def salvar_foto_perfil(arquivo):

    if not arquivo or not arquivo.filename:
        return None

    nome_original = secure_filename(arquivo.filename)

    if "." not in nome_original:
        raise ValueError("Arquivo de imagem inválido.")

    extensao = nome_original.rsplit(".", 1)[1].lower()

    if extensao not in EXTENSOES_PERMITIDAS:
        raise ValueError("Formato de imagem não permitido.")

    validar_conteudo_imagem(arquivo, extensao)

    nome_arquivo = f"{uuid.uuid4().hex}.{extensao}"

    print("===== DIAGNÓSTICO VERCEL BLOB =====")
    for nome in (
        "BLOB_STORE_ID",
        "BLOB_READ_WRITE_TOKEN",
        "VERCEL_BLOB_READ_WRITE_TOKEN",
        "VERCEL_OIDC_TOKEN",
    ):
        print(f"{nome}: {'DISPONÍVEL' if os.getenv(nome) else 'AUSENTE'}")
    print("==================================")

    if usar_vercel_blob():
        return salvar_no_blob(arquivo, f"perfis/{nome_arquivo}")

    caminho = os.path.join(UPLOAD_FOLDER, nome_arquivo)
    arquivo.save(caminho)

    return f"static/uploads/{nome_arquivo}"


# ============================================================
# SALVAR FOTO DE EVOLUCAO
# ============================================================

def salvar_foto_evolucao(arquivo, user_id, historico_id):

    if not arquivo or not arquivo.filename:
        return None

    nome_original = secure_filename(arquivo.filename)

    if "." not in nome_original:
        raise ValueError("Arquivo de imagem inválido.")

    extensao = nome_original.rsplit(".", 1)[1].lower()

    if extensao not in EXTENSOES_PERMITIDAS:
        raise ValueError("Formato de imagem não permitido.")

    validar_conteudo_imagem(arquivo, extensao)

    nome_arquivo = f"{secure_filename(str(historico_id))}.{extensao}"
    pasta_usuario_nome = secure_filename(str(user_id))

    if usar_vercel_blob():
        pathname = f"evolucao/{pasta_usuario_nome}/{nome_arquivo}"
        return salvar_no_blob(arquivo, pathname)

    pasta_usuario = os.path.join(
        UPLOAD_EVOLUCAO_FOLDER,
        pasta_usuario_nome
    )

    os.makedirs(pasta_usuario, exist_ok=True)

    caminho = os.path.join(pasta_usuario, nome_arquivo)
    arquivo.save(caminho)

    return (
        f"static/uploads/evolucao/"
        f"{pasta_usuario_nome}/{nome_arquivo}"
    )


# ============================================================
# REGISTRO DOS BLUEPRINTS
# ============================================================

app.register_blueprint(public_bp)

app.register_blueprint(criar_blueprint_auth(salvar_foto_perfil))

app.register_blueprint(
    criar_blueprint_user(
        FOTO_PADRAO,
        salvar_foto_perfil,
        salvar_foto_evolucao
    )
)

app.register_blueprint(
    criar_blueprint_admin(salvar_foto_perfil)
)


# ============================================================
# EXECUCAO
# ============================================================

if __name__ == "__main__":
    modo_debug = os.getenv("FLASK_DEBUG", "0") == "1"
    app.run(debug=modo_debug)