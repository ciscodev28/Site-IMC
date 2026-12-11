import json
import os
import tempfile

from datetime import datetime

from flask import session
from werkzeug.security import generate_password_hash, check_password_hash

from config.settings import ARQUIVO_BANCO, FOTO_PADRAO


def inicializar_banco():
    """Cria a pasta e o JSON caso ainda não existam."""
    os.makedirs(os.path.dirname(ARQUIVO_BANCO), exist_ok=True)

    if not os.path.exists(ARQUIVO_BANCO):
        with open(ARQUIVO_BANCO, "w", encoding="utf-8") as arquivo:
            json.dump([], arquivo, ensure_ascii=False, indent=4)


def carregar_usuarios():
    """Carrega os registros e aplica valores padrão a campos novos."""
    inicializar_banco()

    try:
        with open(ARQUIVO_BANCO, "r", encoding="utf-8") as arquivo:
            usuarios = json.load(arquivo)

    except json.JSONDecodeError as erro:
        raise RuntimeError(
            "O arquivo data/database.json contém JSON inválido. "
            "Corrija o arquivo antes de continuar."
        ) from erro

    if not isinstance(usuarios, list):
        raise RuntimeError(
            "O database.json deve conter uma lista de usuários."
        )

    alterado = False

    for usuario in usuarios:

        if "excluido" not in usuario:
            usuario["excluido"] = False
            alterado = True

        if "funcao" not in usuario:
            usuario["funcao"] = "comum"
            alterado = True

        if "foto_perfil" not in usuario:
            usuario["foto_perfil"] = FOTO_PADRAO
            alterado = True

    if alterado:
        salvar_usuarios(usuarios)

    return usuarios


def salvar_usuarios(usuarios):
    """Salva o JSON de forma segura."""
    inicializar_banco()

    pasta = os.path.dirname(ARQUIVO_BANCO)
    caminho_temporario = None

    try:
        with tempfile.NamedTemporaryFile(
            "w",
            encoding="utf-8",
            dir=pasta,
            delete=False
        ) as arquivo:

            json.dump(
                usuarios,
                arquivo,
                ensure_ascii=False,
                indent=4
            )

            caminho_temporario = arquivo.name

        os.replace(caminho_temporario, ARQUIVO_BANCO)

    finally:
        if caminho_temporario and os.path.exists(caminho_temporario):
            os.remove(caminho_temporario)


def buscar_usuario_por_id(usuario_id):
    for usuario in carregar_usuarios():

        if usuario.get("id") == usuario_id:
            return usuario

    return None


def buscar_usuario_por_email(email):
    email = (email or "").strip().lower()

    for usuario in carregar_usuarios():

        if usuario.get("email", "").strip().lower() == email:
            return usuario

    return None


def listar_usuarios():
    """Retorna os usuários sem hashes de senha."""

    campos_publicos = (
        "id", "nome", "email", "data_cadastro",
        "funcao", "excluido", "foto_perfil"
    )

    resultado = []

    for usuario in carregar_usuarios():

        resultado.append({
            campo: usuario.get(campo)
            for campo in campos_publicos
        })

    return resultado


def contar_administradores_ativos(usuarios=None):

    if usuarios is None:
        usuarios = carregar_usuarios()

    return sum(
        1 for usuario in usuarios
        if usuario.get("funcao") == "admin"
        and not usuario.get("excluido", False)
    )


def criar_usuario(nome, email, senha, funcao="comum", foto_perfil=None):
    """Cria usuário; a função é comum por padrão."""

    usuarios = carregar_usuarios()

    nome = (nome or "").strip()
    email = (email or "").strip().lower()
    senha = senha or ""

    if not nome or not email or not senha:
        raise ValueError("Nome, e-mail e senha são obrigatórios.")

    if "@" not in email or "." not in email.split("@")[-1]:
        raise ValueError("Informe um e-mail válido.")

    if len(senha) < 8:
        raise ValueError("A senha deve ter pelo menos 8 caracteres.")

    if any(
        usuario.get("email", "").strip().lower() == email
        for usuario in usuarios
    ):
        raise ValueError("Este e-mail já está cadastrado.")

    if funcao not in ("comum", "admin"):
        raise ValueError("Função de usuário inválida.")

    novo_id = max(
        (usuario.get("id", 0) for usuario in usuarios),
        default=0
    ) + 1

    novo_usuario = {
        "id": novo_id,
        "nome": nome,
        "email": email,
        "senha_hash": generate_password_hash(
            senha,
            method="pbkdf2:sha256"
        ),
        "foto_perfil": foto_perfil or FOTO_PADRAO,
        "data_cadastro": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "funcao": funcao,
        "excluido": False
    }

    usuarios.append(novo_usuario)
    salvar_usuarios(usuarios)

    return novo_usuario


def verificar_senha(usuario, senha):
    """Confere a senha informada com o hash armazenado."""

    if not usuario or usuario.get("excluido", False):
        return False

    senha_hash = usuario.get("senha_hash")

    if not senha_hash:
        return False

    return check_password_hash(senha_hash, senha)


def editar_usuario(usuario_id, nome, email, senha=None, foto_perfil=None):
    """Atualiza nome, e-mail, senha e, opcionalmente, a foto."""

    usuarios = carregar_usuarios()

    nome = (nome or "").strip()
    email = (email or "").strip().lower()
    senha = senha or ""

    if not nome or not email:
        raise ValueError("Nome e e-mail são obrigatórios.")

    if "@" not in email or "." not in email.split("@")[-1]:
        raise ValueError("Informe um e-mail válido.")

    usuario_alvo = None

    for usuario in usuarios:

        if usuario.get("id") == usuario_id:
            usuario_alvo = usuario
            break

    if usuario_alvo is None or usuario_alvo.get("excluido", False):
        raise ValueError("Usuário não encontrado ou desativado.")

    for usuario in usuarios:

        if (
            usuario.get("id") != usuario_id
            and usuario.get("email", "").strip().lower() == email
        ):
            raise ValueError("Este e-mail já está sendo utilizado.")

    usuario_alvo["nome"] = nome
    usuario_alvo["email"] = email

    if senha:

        if len(senha) < 8:
            raise ValueError(
                "A nova senha deve ter pelo menos 8 caracteres."
            )

        usuario_alvo["senha_hash"] = generate_password_hash(
            senha,
            method="pbkdf2:sha256"
        )

    if foto_perfil:
        usuario_alvo["foto_perfil"] = foto_perfil

    salvar_usuarios(usuarios)

    return True


def alterar_funcao_usuario(usuario_id, nova_funcao, administrador_atual_id):
    """Altera a função sem remover o último administrador."""

    if nova_funcao not in ("comum", "admin"):
        raise ValueError("Função inválida.")

    usuarios = carregar_usuarios()

    alvo = next(
        (u for u in usuarios if u.get("id") == usuario_id),
        None
    )

    if alvo is None or alvo.get("excluido", False):
        raise ValueError("Usuário não encontrado ou desativado.")

    if (
        alvo.get("funcao") == "admin"
        and nova_funcao != "admin"
        and contar_administradores_ativos(usuarios) <= 1
    ):
        raise ValueError(
            "Não é possível remover o último administrador."
        )

    alvo["funcao"] = nova_funcao
    salvar_usuarios(usuarios)

    if usuario_id == administrador_atual_id:
        session["funcao"] = nova_funcao

    return True


def excluir_usuario(usuario_id):
    """Exclusão lógica: preserva o registro no banco."""

    usuarios = carregar_usuarios()

    alvo = next(
        (u for u in usuarios if u.get("id") == usuario_id),
        None
    )

    if alvo is None or alvo.get("excluido", False):
        return False

    if (
        alvo.get("funcao") == "admin"
        and contar_administradores_ativos(usuarios) <= 1
    ):
        raise ValueError(
            "Não é possível excluir o último administrador."
        )

    alvo["excluido"] = True
    salvar_usuarios(usuarios)

    return True


def reativar_usuario(usuario_id):

    usuarios = carregar_usuarios()

    alvo = next(
        (u for u in usuarios if u.get("id") == usuario_id),
        None
    )

    if alvo is None or not alvo.get("excluido", False):
        return False

    alvo["excluido"] = False
    salvar_usuarios(usuarios)

    return True
