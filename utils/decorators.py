
from functools import wraps

from flask import abort, session

from services.auth_service import buscar_usuario_por_id


def login_required(funcao):
    @wraps(funcao)
    def decorada(*args, **kwargs):
        user_id = session.get("user_id")

        if user_id is None:
            abort(401)

        usuario = buscar_usuario_por_id(user_id)

        if usuario is None or usuario.get("excluido", False):
            session.clear()
            abort(401)

        session["user_id"] = usuario["id"]
        session["nome"] = usuario["nome"]
        session["email"] = usuario["email"]
        session["role"] = usuario["funcao"]

        # Compatibilidade temporária com partes antigas do projeto.
        session["funcao"] = usuario["funcao"]

        return funcao(*args, **kwargs)

    return decorada


def admin_required(funcao):
    @wraps(funcao)
    def decorada(*args, **kwargs):
        user_id = session.get("user_id")

        if user_id is None:
            abort(401)

        usuario = buscar_usuario_por_id(user_id)

        if usuario is None or usuario.get("excluido", False):
            session.clear()
            abort(401)

        session["user_id"] = usuario["id"]
        session["nome"] = usuario["nome"]
        session["email"] = usuario["email"]
        session["role"] = usuario["funcao"]

        # Compatibilidade temporária com partes antigas do projeto.
        session["funcao"] = usuario["funcao"]

        if session.get("role") != "admin":
            abort(403)

        return funcao(*args, **kwargs)

    return decorada
