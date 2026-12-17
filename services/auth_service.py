
from datetime import datetime
import math

from flask import session
from werkzeug.security import generate_password_hash, check_password_hash

from firebase_admin import firestore

from config.firebase_config import obter_db
from config.settings import FOTO_PADRAO


COLECAO_USUARIOS = "usuarios"
COLECAO_EMAILS = "_emails"
COLECAO_CONTROLES = "_controles"


def _normalizar_email(email):
    return (email or "").strip().lower()


def _referencia_controle_admins(db):
    return (
        db.collection(COLECAO_CONTROLES)
        .document("admins_ativos")
    )


def _obter_total_admins_transacao(transaction, referencia):
    documento = referencia.get(transaction=transaction)

    if not documento.exists:
        raise RuntimeError(
            "O contador de administradores ainda não foi inicializado. "
            "Execute inicializar_contador_administradores() primeiro."
        )

    dados = documento.to_dict() or {}

    if dados.get("pronto") is not True:
        raise RuntimeError(
            "O contador de administradores não está pronto."
        )

    return documento, int(dados.get("total", 0))


def _indice_emails_inicializado(db):
    documento = (
        db.collection(COLECAO_CONTROLES)
        .document("indice_emails")
        .get()
    )

    return (
        documento.exists
        and (documento.to_dict() or {}).get("pronto") is True
    )


def inicializar_banco():
    """Verifica a conexão com o Firestore."""
    obter_db()


def inicializar_indice_emails():
    """
    Cria o índice de e-mails dos usuários existentes.
    """
    db = obter_db()

    usuarios = db.collection(COLECAO_USUARIOS).stream()

    emails_encontrados = {}
    reservas = []

    for documento in usuarios:
        dados = documento.to_dict() or {}
        email = _normalizar_email(dados.get("email"))

        if not email:
            raise ValueError(
                f"O usuário do documento {documento.id} não possui e-mail."
            )

        user_id = dados.get("user_id")

        if user_id is None:
            user_id = int(documento.id)

        if email in emails_encontrados:
            outro_id = emails_encontrados[email]

            raise ValueError(
                f"E-mail duplicado encontrado entre os usuários "
                f"{outro_id} e {user_id}: {email}"
            )

        emails_encontrados[email] = user_id
        reservas.append((email, user_id))

    lote = db.batch()

    for email, user_id in reservas:
        referencia = (
            db.collection(COLECAO_EMAILS)
            .document(email)
        )

        lote.set(
            referencia,
            {"user_id": user_id}
        )

    referencia_controle = (
        db.collection(COLECAO_CONTROLES)
        .document("indice_emails")
    )

    lote.set(
        referencia_controle,
        {
            "pronto": True,
            "total_usuarios": len(reservas),
            "atualizado_em": firestore.SERVER_TIMESTAMP,
        }
    )

    lote.commit()

    return len(reservas)


def inicializar_contador_administradores():
    """
    Inicializa uma única vez o contador de administradores ativos.

    Execute esta função antes de liberar as operações administrativas
    que alteram função ou status de usuários.
    """
    db = obter_db()

    usuarios = carregar_usuarios()
    total = contar_administradores_ativos(usuarios)

    referencia = _referencia_controle_admins(db)
    transacao = db.transaction()

    @firestore.transactional
    def inicializar(transaction):
        documento = referencia.get(transaction=transaction)

        if documento.exists:
            dados = documento.to_dict() or {}

            if dados.get("pronto") is True:
                return int(dados.get("total", 0))

        transaction.set(
            referencia,
            {
                "pronto": True,
                "total": total,
                "atualizado_em": firestore.SERVER_TIMESTAMP,
            }
        )

        return total

    return inicializar(transacao)


def _converter_usuario(documento):
    """Converte o documento do Firestore para o formato usado pelo Flask."""

    if not documento.exists:
        return None

    dados = documento.to_dict() or {}

    foto_perfil = dados.get("foto_perfil")

    if foto_perfil in (
        None,
        "",
        "static/images/default_avatar.png",
        "static/images/default-avatar.png",
    ):
        foto_perfil = FOTO_PADRAO

    return {
        **dados,
        "id": (
            dados.get("user_id")
            if dados.get("user_id") is not None
            else int(documento.id)
        ),
        "funcao": dados.get("role", "comum"),
        "excluido": not dados.get("ativo", True),
        "foto_perfil": foto_perfil,
    }


def carregar_usuarios():
    """Carrega os usuários do Firestore no formato compatível com o app."""
    db = obter_db()
    documentos = db.collection(COLECAO_USUARIOS).stream()

    usuarios = [
        usuario
        for documento in documentos
        if (usuario := _converter_usuario(documento)) is not None
    ]

    return sorted(usuarios, key=lambda usuario: usuario["id"])


def salvar_usuarios(usuarios):
    """
    Compatibilidade temporária com rotas antigas.

    Não altera e-mails, funções ou status das contas.
    Alterações de e-mail devem passar por editar_usuario().
    Alterações administrativas devem passar pelas funções específicas.
    """
    db = obter_db()
    colecao = db.collection(COLECAO_USUARIOS)
    lote = db.batch()

    for usuario in usuarios:
        usuario_id = usuario.get("id")

        if usuario_id is None:
            continue

        dados = {
            "user_id": usuario_id,
            "nome": usuario.get("nome"),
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

    documento = (
        db.collection(COLECAO_USUARIOS)
        .document(str(usuario_id))
        .get()
    )

    return _converter_usuario(documento)


def buscar_usuario_por_email(email):
    email = _normalizar_email(email)

    if not email:
        return None

    db = obter_db()

    if _indice_emails_inicializado(db):
        reserva = (
            db.collection(COLECAO_EMAILS)
            .document(email)
            .get()
        )

        if reserva.exists:
            user_id = reserva.to_dict().get("user_id")

            return buscar_usuario_por_id(user_id)

        return None

    resultados = (
        db.collection(COLECAO_USUARIOS)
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
    documentos = db.collection(COLECAO_USUARIOS).stream()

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
    """Cria um usuário e reserva seu e-mail atomicamente."""

    nome = (nome or "").strip()
    email = _normalizar_email(email)
    senha = senha or ""

    if not nome or not email or not senha:
        raise ValueError("Nome, e-mail e senha são obrigatórios.")

    if "@" not in email or "." not in email.split("@")[-1]:
        raise ValueError("Informe um e-mail válido.")

    if len(senha) < 8:
        raise ValueError("A senha deve ter pelo menos 8 caracteres.")

    if funcao not in ("comum", "admin"):
        raise ValueError("Função de usuário inválida.")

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

        if not math.isfinite(altura) or altura <= 0:
            raise ValueError(
                "Informe uma altura válida e positiva."
            )
    else:
        altura = None

    sexo = (sexo or "").strip().lower() or None

    if sexo not in (None, "masculino", "feminino"):
        raise ValueError("Informe um sexo válido.")

    db = obter_db()

    if not _indice_emails_inicializado(db):
        raise RuntimeError(
            "O índice de e-mails ainda não foi inicializado. "
            "Execute inicializar_indice_emails() antes de cadastrar usuários."
        )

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

    referencia_email = (
        db.collection(COLECAO_EMAILS)
        .document(email)
    )

    referencia_usuario = (
        db.collection(COLECAO_USUARIOS)
        .document(str(novo_id))
    )

    referencia_admins = _referencia_controle_admins(db)

    transacao = db.transaction()

    @firestore.transactional
    def cadastrar(transaction):
        reserva = referencia_email.get(transaction=transaction)

        if reserva.exists:
            raise ValueError("Este e-mail já está cadastrado.")

        total_admins = None

        if funcao == "admin":
            _, total_admins = _obter_total_admins_transacao(
                transaction,
                referencia_admins
            )

        transaction.set(referencia_email, {"user_id": novo_id})
        transaction.set(referencia_usuario, novo_usuario)

        if funcao == "admin":
            transaction.update(
                referencia_admins,
                {
                    "total": total_admins + 1,
                    "atualizado_em": firestore.SERVER_TIMESTAMP
                }
            )

    cadastrar(transacao)

    return _converter_usuario(referencia_usuario.get())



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
    """Atualiza os dados do usuário e seu e-mail atomicamente."""

    nome = (nome or "").strip()
    email = _normalizar_email(email)
    senha = senha or ""

    if not nome or not email:
        raise ValueError("Nome e e-mail são obrigatórios.")

    if "@" not in email or "." not in email.split("@")[-1]:
        raise ValueError("Informe um e-mail válido.")

    db = obter_db()

    if not _indice_emails_inicializado(db):
        raise RuntimeError(
            "O índice de e-mails ainda não foi inicializado. "
            "Execute inicializar_indice_emails() antes de editar usuários."
        )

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

            if not math.isfinite(altura) or altura <= 0:
                raise ValueError(
                    "Informe uma altura válida e positiva."
                )

            atualizacoes["altura"] = altura

    if funcao is not None:
        if funcao not in ("comum", "admin"):
            raise ValueError("Função inválida.")

        atualizacoes["role"] = funcao

    referencia_usuario = (
        db.collection(COLECAO_USUARIOS)
        .document(str(usuario_id))
    )

    referencia_email_novo = (
        db.collection(COLECAO_EMAILS)
        .document(email)
    )

    transacao = db.transaction()

    @firestore.transactional
    def atualizar(transaction):
        documento_usuario = referencia_usuario.get(
            transaction=transaction
        )

        if not documento_usuario.exists:
            raise ValueError("Usuário não encontrado.")

        dados_atuais = documento_usuario.to_dict() or {}

        if not dados_atuais.get("ativo", True):
            raise ValueError("Usuário não encontrado ou desativado.")

        email_antigo = _normalizar_email(dados_atuais.get("email"))

        reserva_nova = referencia_email_novo.get(
            transaction=transaction
        )

        referencia_email_antigo = (
            db.collection(COLECAO_EMAILS)
            .document(email_antigo)
        )

        reserva_antiga = None

        if email != email_antigo:
            reserva_antiga = referencia_email_antigo.get(
                transaction=transaction
            )

        total_admins = None
        documento_controle = None
        referencia_controle = None

        funcao_atual = dados_atuais.get("role", "comum")
        funcao_nova = funcao if funcao is not None else funcao_atual

        if funcao is not None and funcao_nova != funcao_atual:
            referencia_controle = _referencia_controle_admins(db)

            documento_controle, total_admins = (
                _obter_total_admins_transacao(
                    transaction,
                    referencia_controle
                )
            )

            if funcao_atual == "admin" and funcao_nova != "admin":
                if total_admins <= 1:
                    raise ValueError(
                        "Não é possível remover o último administrador."
                    )

                total_admins -= 1

            elif funcao_atual != "admin" and funcao_nova == "admin":
                total_admins += 1

        if reserva_nova.exists:
            dono_email = reserva_nova.to_dict().get("user_id")

            if str(dono_email) != str(usuario_id):
                raise ValueError(
                    "Este e-mail já está sendo utilizado."
                )

        if email != email_antigo:
            transaction.set(
                referencia_email_novo,
                {"user_id": usuario_id}
            )

            if (
                reserva_antiga is not None
                and reserva_antiga.exists
                and str(
                    reserva_antiga.to_dict().get("user_id")
                ) == str(usuario_id)
            ):
                transaction.delete(referencia_email_antigo)

        elif not reserva_nova.exists:
            transaction.set(
                referencia_email_novo,
                {"user_id": usuario_id}
            )

        transaction.update(
            referencia_usuario,
            atualizacoes
        )

        if documento_controle is not None:
            transaction.update(
                referencia_controle,
                {
                    "total": total_admins,
                    "atualizado_em": firestore.SERVER_TIMESTAMP,
                }
            )

    atualizar(transacao)

    if (
        funcao is not None
        and str(usuario_id) == str(administrador_atual_id)
    ):
        session["role"] = funcao

    return True


def alterar_funcao_usuario(usuario_id, nova_funcao, administrador_atual_id):
    """Altera a função com proteção transacional do último administrador."""

    if nova_funcao not in ("comum", "admin"):
        raise ValueError("Função inválida.")

    db = obter_db()

    referencia_usuario = (
        db.collection(COLECAO_USUARIOS)
        .document(str(usuario_id))
    )

    referencia_controle = _referencia_controle_admins(db)

    transacao = db.transaction()

    @firestore.transactional
    def alterar(transaction):
        documento_usuario = referencia_usuario.get(
            transaction=transaction
        )

        if not documento_usuario.exists:
            raise ValueError("Usuário não encontrado ou desativado.")

        dados = documento_usuario.to_dict() or {}

        if not dados.get("ativo", True):
            raise ValueError("Usuário não encontrado ou desativado.")

        funcao_atual = dados.get("role", "comum")

        if funcao_atual == nova_funcao:
            return True

        documento_controle, total_admins = (
            _obter_total_admins_transacao(
                transaction,
                referencia_controle
            )
        )

        if funcao_atual == "admin" and nova_funcao != "admin":
            if total_admins <= 1:
                raise ValueError(
                    "Não é possível remover o último administrador."
                )

            total_admins -= 1

        elif funcao_atual != "admin" and nova_funcao == "admin":
            total_admins += 1

        transaction.update(
            referencia_usuario,
            {"role": nova_funcao}
        )

        transaction.update(
            referencia_controle,
            {
                "total": total_admins,
                "atualizado_em": firestore.SERVER_TIMESTAMP,
            }
        )

        return True

    resultado = alterar(transacao)

    if str(usuario_id) == str(administrador_atual_id):
        session["role"] = nova_funcao

    return resultado


def excluir_usuario(usuario_id):
    """Desativa a conta com proteção transacional do último administrador."""

    db = obter_db()

    referencia_usuario = (
        db.collection(COLECAO_USUARIOS)
        .document(str(usuario_id))
    )

    referencia_controle = _referencia_controle_admins(db)

    transacao = db.transaction()

    @firestore.transactional
    def desativar(transaction):
        documento_usuario = referencia_usuario.get(
            transaction=transaction
        )

        if not documento_usuario.exists:
            return False

        dados = documento_usuario.to_dict() or {}

        if not dados.get("ativo", True):
            return False

        funcao = dados.get("role", "comum")

        documento_controle = None
        total_admins = None

        if funcao == "admin":
            documento_controle, total_admins = (
                _obter_total_admins_transacao(
                    transaction,
                    referencia_controle
                )
            )

            if total_admins <= 1:
                raise ValueError(
                    "Não é possível excluir o último administrador."
                )

            total_admins -= 1

        transaction.update(
            referencia_usuario,
            {"ativo": False}
        )

        if documento_controle is not None:
            transaction.update(
                referencia_controle,
                {
                    "total": total_admins,
                    "atualizado_em": firestore.SERVER_TIMESTAMP,
                }
            )

        return True

    return desativar(transacao)


def reativar_usuario(usuario_id):
    """Reativa uma conta e atualiza o contador se for administrador."""

    db = obter_db()

    referencia_usuario = (
        db.collection(COLECAO_USUARIOS)
        .document(str(usuario_id))
    )

    referencia_controle = _referencia_controle_admins(db)

    transacao = db.transaction()

    @firestore.transactional
    def reativar(transaction):
        documento_usuario = referencia_usuario.get(
            transaction=transaction
        )

        if not documento_usuario.exists:
            return False

        dados = documento_usuario.to_dict() or {}

        if dados.get("ativo", True):
            return False

        funcao = dados.get("role", "comum")

        documento_controle = None
        total_admins = None

        if funcao == "admin":
            documento_controle, total_admins = (
                _obter_total_admins_transacao(
                    transaction,
                    referencia_controle
                )
            )

            total_admins += 1

        transaction.update(
            referencia_usuario,
            {"ativo": True}
        )

        if documento_controle is not None:
            transaction.update(
                referencia_controle,
                {
                    "total": total_admins,
                    "atualizado_em": firestore.SERVER_TIMESTAMP,
                }
            )

        return True

    return reativar(transacao)
