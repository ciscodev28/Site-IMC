from datetime import datetime

from flask import session
from werkzeug.security import generate_password_hash, check_password_hash

from firebase_admin import firestore

from config.firebase_config import obter_db
from config.settings import FOTO_PADRAO


def inicializar_banco():
    """Verifica a conexão com o Firestore."""
    obter_db()


def _converter_usuario(documento):
    """Converte o documento do Firestore para o formato usado pelo Flask."""
    if not documento.exists:
        return None

    dados = documento.to_dict() or {}

    return {
        **dados,
        "id": dados.get("user_id") if dados.get("user_id") is not None else int(documento.id),
        "funcao": dados.get("role", "comum"),
        "excluido": not dados.get("ativo", True),
        "foto_perfil": dados.get("foto_perfil") or FOTO_PADRAO,
    }


def carregar_usuarios():
    """Carrega os usuários do Firestore no formato compatível com o app."""
    db = obter_db()
    documentos = db.collection("usuarios").stream()

    usuarios = [
        usuario
        for documento in documentos
        if (usuario := _converter_usuario(documento)) is not None
    ]

    return sorted(usuarios, key=lambda usuario: usuario["id"])


def salvar_usuarios(usuarios):
    """
    Compatibilidade temporária com as rotas antigas.
    Atualiza os documentos no Firestore, sem gravar no JSON.
    """
    db = obter_db()
    colecao = db.collection("usuarios")
    lote = db.batch()

    for usuario in usuarios:
        usuario_id = usuario.get("id")

        if usuario_id is None:
            continue

        dados = {
            "user_id": usuario_id,
            "nome": usuario.get("nome"),
            "email": usuario.get("email"),
            "role": usuario.get("funcao", "comum"),
            "ativo": not usuario.get("excluido", False),
            "foto_perfil": usuario.get("foto_perfil") or FOTO_PADRAO,
            "data_cadastro": usuario.get("data_cadastro"),
        }

        if usuario.get("senha_hash"):
            dados["senha_hash"] = usuario["senha_hash"]

        if "dados_imc" in usuario:
            dados["dados_imc"] = usuario["dados_imc"]

        for campo in ("idade", "sexo", "altura"):
            if campo in usuario:
                dados[campo] = usuario[campo]

        lote.set(
            colecao.document(str(usuario_id)),
            dados,
            merge=True
        )

    lote.commit()


def buscar_usuario_por_id(usuario_id):
    db = obter_db()
    documento = db.collection("usuarios").document(str(usuario_id)).get()
    return _converter_usuario(documento)


def buscar_usuario_por_email(email):
    email = (email or "").strip().lower()

    if not email:
        return None

    db = obter_db()
    resultados = (
        db.collection("usuarios")
        .where("email", "==", email)
        .limit(1)
        .stream()
    )

    documento = next(iter(resultados), None)

    if documento is None:
        return None

    return _converter_usuario(documento)


def listar_usuarios():
    """Retorna os usuários sem os hashes de senha."""
    campos_publicos = (
        "id",
        "nome",
        "email",
        "data_cadastro",
        "funcao",
        "excluido",
        "foto_perfil",
    )

    return [
        {
            campo: usuario.get(campo)
            for campo in campos_publicos
        }
        for usuario in carregar_usuarios()
    ]


def contar_administradores_ativos(usuarios=None):
    if usuarios is None:
        usuarios = carregar_usuarios()

    return sum(
        1
        for usuario in usuarios
        if usuario.get("funcao") == "admin"
        and not usuario.get("excluido", False)
    )


def _proximo_id_usuario(db):
    """Gera IDs numéricos usando um contador transacional do Firestore."""
    documentos = db.collection("usuarios").stream()

    ids_existentes = [
        dados.get("user_id", 0)
        for documento in documentos
        if (dados := documento.to_dict())
        and isinstance(dados.get("user_id", 0), int)
    ]

    maior_id = max(ids_existentes, default=0)

    referencia = db.collection("_contadores").document("usuarios")
    transacao = db.transaction()

    @firestore.transactional
    def incrementar(transaction):
        documento = referencia.get(transaction=transaction)

        if documento.exists:
            proximo_id = documento.to_dict().get("ultimo_id", maior_id) + 1
        else:
            proximo_id = maior_id + 1

        transaction.set(
            referencia,
            {"ultimo_id": proximo_id},
            merge=True
        )

        return proximo_id

    return incrementar(transacao)


def criar_usuario(
    nome,
    email,
    senha,
    funcao="comum",
    foto_perfil=None,
    idade=None,
    sexo=None,
    altura=None
):
    """Cria um usuário diretamente no Firestore."""

    nome = (nome or "").strip()
    email = (email or "").strip().lower()
    senha = senha or ""

    if not nome or not email or not senha:
        raise ValueError("Nome, e-mail e senha são obrigatórios.")

    if "@" not in email or "." not in email.split("@")[-1]:
        raise ValueError("Informe um e-mail válido.")

    if len(senha) < 8:
        raise ValueError("A senha deve ter pelo menos 8 caracteres.")

    if funcao not in ("comum", "admin"):
        raise ValueError("Função de usuário inválida.")

    if buscar_usuario_por_email(email) is not None:
        raise ValueError("Este e-mail já está cadastrado.")

    if idade not in (None, ""):
        try:
            idade = int(idade)
        except (ValueError, TypeError):
            raise ValueError("Informe uma idade válida.")

        if idade <= 0:
            raise ValueError("A idade deve ser positiva.")
    else:
        idade = None

    if altura not in (None, ""):
        try:
            altura = float(altura)
        except (ValueError, TypeError):
            raise ValueError("Informe uma altura válida.")

        if altura <= 0:
            raise ValueError("A altura deve ser positiva.")
    else:
        altura = None

    sexo = (sexo or "").strip().lower() or None

    if sexo not in (None, "masculino", "feminino"):
        raise ValueError("Informe um sexo válido.")

    db = obter_db()
    novo_id = _proximo_id_usuario(db)

    novo_usuario = {
        "user_id": novo_id,
        "nome": nome,
        "email": email,
        "senha_hash": generate_password_hash(
            senha,
            method="pbkdf2:sha256"
        ),
        "foto_perfil": foto_perfil or FOTO_PADRAO,
        "data_cadastro": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "role": funcao,
        "ativo": True,
        "idade": idade,
        "sexo": sexo,
        "altura": altura,
    }

    db.collection("usuarios").document(str(novo_id)).set(novo_usuario)

    return _converter_usuario(
        db.collection("usuarios").document(str(novo_id)).get()
    )


def verificar_senha(usuario, senha):
    """Confere a senha informada com o hash armazenado."""

    if not usuario or usuario.get("excluido", False):
        return False

    senha_hash = usuario.get("senha_hash")

    if not senha_hash:
        return False

    return check_password_hash(senha_hash, senha or "")



def editar_usuario(
    usuario_id,
    nome,
    email,
    senha=None,
    foto_perfil=None,
    idade=None,
    sexo=None,
    altura=None,
    funcao=None,
    administrador_atual_id=None
):
    """Atualiza os dados do usuário no Firestore."""

    nome = (nome or "").strip()
    email = (email or "").strip().lower()
    senha = senha or ""

    if not nome or not email:
        raise ValueError("Nome e e-mail são obrigatórios.")

    if "@" not in email or "." not in email.split("@")[-1]:
        raise ValueError("Informe um e-mail válido.")

    usuario_alvo = buscar_usuario_por_id(usuario_id)

    if usuario_alvo is None or usuario_alvo.get("excluido", False):
        raise ValueError("Usuário não encontrado ou desativado.")

    usuario_com_email = buscar_usuario_por_email(email)

    if (
        usuario_com_email is not None
        and usuario_com_email.get("id") != usuario_id
    ):
        raise ValueError("Este e-mail já está sendo utilizado.")

    atualizacoes = {
        "nome": nome,
        "email": email,
    }

    if senha:
        if len(senha) < 8:
            raise ValueError(
                "A nova senha deve ter pelo menos 8 caracteres."
            )

        atualizacoes["senha_hash"] = generate_password_hash(
            senha,
            method="pbkdf2:sha256"
        )

    if foto_perfil:
        atualizacoes["foto_perfil"] = foto_perfil

    if idade is not None:
        if idade == "":
            atualizacoes["idade"] = None
        else:
            try:
                idade = int(idade)
            except (ValueError, TypeError):
                raise ValueError("Informe uma idade válida.")

            if idade <= 0:
                raise ValueError("A idade deve ser positiva.")

            atualizacoes["idade"] = idade

    if sexo is not None:
        sexo = sexo.strip().lower() or None

        if sexo not in (None, "masculino", "feminino"):
            raise ValueError("Informe um sexo válido.")

        atualizacoes["sexo"] = sexo

    if altura is not None:
        if altura == "":
            atualizacoes["altura"] = None
        else:
            try:
                altura = float(altura)
            except (ValueError, TypeError):
                raise ValueError("Informe uma altura válida.")

            if altura <= 0:
                raise ValueError("A altura deve ser positiva.")

            atualizacoes["altura"] = altura

    # Validação da função administrativa.
    if funcao is not None:

        if funcao not in ("comum", "admin"):
            raise ValueError("Função inválida.")

        if (
            usuario_alvo.get("funcao") == "admin"
            and funcao != "admin"
        ):
            usuarios = carregar_usuarios()

            if contar_administradores_ativos(usuarios) <= 1:
                raise ValueError(
                    "Não é possível remover o último administrador."
                )

        atualizacoes["role"] = funcao

    # Uma única atualização do documento no Firestore.
    db = obter_db()

    db.collection("usuarios").document(str(usuario_id)).update(
        atualizacoes
    )

    if (
        funcao is not None
        and usuario_id == administrador_atual_id
    ):
        session["funcao"] = funcao

    return True

def alterar_funcao_usuario(usuario_id, nova_funcao, administrador_atual_id):
    """Altera a função sem remover o último administrador."""

    if nova_funcao not in ("comum", "admin"):
        raise ValueError("Função inválida.")

    usuarios = carregar_usuarios()

    alvo = next(
        (usuario for usuario in usuarios if usuario.get("id") == usuario_id),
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

    db = obter_db()
    db.collection("usuarios").document(str(usuario_id)).update(
        {"role": nova_funcao}
    )

    if usuario_id == administrador_atual_id:
        session["funcao"] = nova_funcao

    return True


def excluir_usuario(usuario_id):
    """Desativa a conta sem apagar o documento do Firestore."""

    usuarios = carregar_usuarios()

    alvo = next(
        (usuario for usuario in usuarios if usuario.get("id") == usuario_id),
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

    db = obter_db()
    db.collection("usuarios").document(str(usuario_id)).update(
        {"ativo": False}
    )

    return True


def reativar_usuario(usuario_id):
    """Reativa uma conta desativada."""

    usuario = buscar_usuario_por_id(usuario_id)

    if usuario is None or not usuario.get("excluido", False):
        return False

    db = obter_db()
    db.collection("usuarios").document(str(usuario_id)).update(
        {"ativo": True}
    )

    return True
