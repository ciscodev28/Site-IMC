import json
from pathlib import Path

from dotenv import load_dotenv

from config.firebase_config import obter_db

from services.auth_service import (
    inicializar_indice_emails,
    inicializar_contador_administradores,
)

from config.settings import (
    ARQUIVO_BANCO,
    FOTO_PADRAO
)

load_dotenv(Path(".env"), override=True)


def carregar_usuarios_json():
    caminho = Path(ARQUIVO_BANCO)

    if not caminho.is_file():
        raise FileNotFoundError(
            "O arquivo database.json não foi encontrado."
        )

    with caminho.open("r", encoding="utf-8") as arquivo:
        usuarios = json.load(arquivo)

    if not isinstance(usuarios, list):
        raise ValueError(
            "O database.json precisa conter uma lista de usuários."
        )

    return usuarios


def preparar_usuario(usuario):
    if not isinstance(usuario, dict):
        raise ValueError("Foi encontrado um usuário com formato inválido.")

    usuario_id = usuario.get("id")

    if not isinstance(usuario_id, int) or usuario_id <= 0:
        raise ValueError("Foi encontrado um ID de usuário inválido.")

    campos_obrigatorios = (
        "nome",
        "email",
        "senha_hash",
        "funcao",
        "excluido"
    )

    for campo in campos_obrigatorios:
        if campo not in usuario:
            raise ValueError(
                f"Usuário {usuario_id}: campo {campo} ausente."
            )

    if usuario["funcao"] not in ("comum", "admin"):
        raise ValueError(
            f"Usuário {usuario_id}: função inválida."
        )

    if not isinstance(usuario["excluido"], bool):
        raise ValueError(
            f"Usuário {usuario_id}: situação inválida."
        )

    if not isinstance(usuario["nome"], str) or not usuario["nome"].strip():
        raise ValueError(f"Usuário {usuario_id}: nome inválido.")

    if not isinstance(usuario["email"], str) or not usuario["email"].strip():
        raise ValueError(f"Usuário {usuario_id}: e-mail inválido.")

    if not isinstance(usuario["senha_hash"], str) or not usuario["senha_hash"]:
        raise ValueError(f"Usuário {usuario_id}: senha inválida.")

    foto_perfil = usuario.get("foto_perfil")

    if foto_perfil in (
        None,
        "",
        "static/images/default_avatar.png",
        "static/images/default-avatar.png"
    ):
        foto_perfil = FOTO_PADRAO

    dados = {
        "user_id": usuario_id,
        "nome": usuario["nome"],
        "email": usuario["email"].strip().lower(),
        "senha_hash": usuario["senha_hash"],
        "role": usuario["funcao"],
        "ativo": not usuario["excluido"],
        "foto_perfil": foto_perfil,
        "data_cadastro": usuario.get("data_cadastro")
    }

    for campo in ("idade", "sexo", "altura"):
        if campo in usuario:
            dados[campo] = usuario[campo]

    return usuario_id, dados


def migrar_usuarios():
    usuarios = carregar_usuarios_json()

    ids_encontrados = set()
    emails_encontrados = set()
    documentos = []

    for usuario in usuarios:
        usuario_id, dados = preparar_usuario(usuario)

        if usuario_id in ids_encontrados:
            raise ValueError(
                f"ID duplicado encontrado: {usuario_id}."
            )

        if dados["email"] in emails_encontrados:
            raise ValueError(
                "Existem e-mails duplicados no banco antigo."
            )

        ids_encontrados.add(usuario_id)
        emails_encontrados.add(dados["email"])
        documentos.append((usuario_id, dados))

    db = obter_db()
    colecao = db.collection("usuarios")

    migrados = 0
    existentes = 0

    for usuario_id, dados in documentos:
        referencia = colecao.document(str(usuario_id))

        if referencia.get().exists:
            existentes += 1
            print(
                f"Usuário ID {usuario_id}: documento já existe; "
                "não foi alterado."
            )
            continue

        referencia.set(dados)
        migrados += 1

        print(f"Usuário ID {usuario_id}: migrado.")

    print("\nInicializando índice de e-mails...")
    total_emails = inicializar_indice_emails()
    print(
        f"Índice de e-mails pronto: {total_emails} usuário(s).")
    print("Inicializando contador de administradores...")

    total_admins = inicializar_contador_administradores()
    print(
        f"Contador de administradores pronto: {total_admins}."
    )
    print("\nMigração e preparação do Firestore finalizadas.")

if __name__ == "__main__":
    migrar_usuarios()
