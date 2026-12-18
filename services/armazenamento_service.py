import mimetypes
import os
from io import BytesIO
from pathlib import Path

from flask import abort, send_file, send_from_directory

from config.settings import BASE_DIR


PREFIXO_BLOB = "blob:"


def usar_vercel_blob():
    """Identifica se o projeto deve utilizar o Vercel Blob."""

    if os.getenv("VERCEL") == "1":
        return True

    variaveis_blob = (
        "BLOB_STORE_ID",
        "BLOB_READ_WRITE_TOKEN",
        "VERCEL_BLOB_READ_WRITE_TOKEN",
        "VERCEL_OIDC_TOKEN",
    )

    return any(os.getenv(nome) for nome in variaveis_blob)


def obter_cliente_blob():
    """Obtém a API síncrona oficial do Vercel Blob."""

    try:
        from vercel.blob import sync as blob
    except ImportError as erro:
        raise RuntimeError(
            "Instale a dependência vercel para utilizar o armazenamento."
        ) from erro

    return blob


def salvar_no_blob(arquivo, pathname):
    """Salva uma imagem em um armazenamento privado."""

    if not arquivo or not arquivo.filename:
        return None

    arquivo.stream.seek(0)
    conteudo = arquivo.stream.read()
    arquivo.stream.seek(0)

    if not conteudo:
        raise ValueError("O arquivo de imagem está vazio.")

    tipo_conteudo = mimetypes.guess_type(pathname)[0]

    resultado = obter_cliente_blob().put_blob(
        pathname,
        conteudo,
        access="private",
        content_type=tipo_conteudo or "application/octet-stream",
    )

    return f"{PREFIXO_BLOB}{resultado.pathname}"


def enviar_imagem(caminho):
    """
    Entrega uma imagem privada do Blob ou uma imagem local permitida.
    A rota deve verificar a autorização antes de chamar esta função.
    """

    if not isinstance(caminho, str) or not caminho.strip():
        abort(404)

    caminho = caminho.strip().replace("\\", "/")

    if caminho.startswith(PREFIXO_BLOB):
        pathname = caminho[len(PREFIXO_BLOB):]

        if not pathname:
            abort(404)

        resultado = obter_cliente_blob().get_blob(
            pathname,
            access="private",
        )

        resposta = send_file(
            BytesIO(resultado.body),
            mimetype=(
                resultado.metadata.content_type
                or mimetypes.guess_type(pathname)[0]
                or "application/octet-stream"
            ),
            as_attachment=False,
            max_age=0,
        )

    else:
        if not caminho.startswith(("static/uploads/", "static/images/")):
            abort(404)

        caminho_relativo = caminho[len("static/"):]
        pasta_static = Path(BASE_DIR) / "static"

        resposta = send_from_directory(
            pasta_static,
            caminho_relativo,
            max_age=0,
        )

    resposta.headers["Cache-Control"] = "private, no-store"
    resposta.headers["X-Content-Type-Options"] = "nosniff"

    return resposta


def excluir_imagem(caminho):
    """Remove uma imagem do Blob ou do armazenamento local."""

    if not isinstance(caminho, str) or not caminho:
        return

    caminho = caminho.replace("\\", "/")

    if caminho.startswith(PREFIXO_BLOB):
        pathname = caminho[len(PREFIXO_BLOB):]

        if pathname:
            obter_cliente_blob().delete_blob(pathname)

        return

    if not caminho.startswith("static/uploads/"):
        return

    pasta_base = Path(BASE_DIR).resolve()
    arquivo = (pasta_base / caminho).resolve()

    if pasta_base not in arquivo.parents:
        raise ValueError("Caminho de imagem inválido.")

    if arquivo.is_file():
        arquivo.unlink()
