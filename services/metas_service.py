
from datetime import datetime, timezone
import math
import uuid

from firebase_admin import firestore
from google.cloud.firestore_v1.base_query import FieldFilter

from config.firebase_config import obter_db


COLECAO_METAS = "metas"


def _converter_meta(documento):
    """Converte um documento do Firestore em dicionário."""

    if not documento.exists:
        return None

    dados = documento.to_dict() or {}
    dados["meta_id"] = documento.id

    return dados


def criar_meta(user_id, titulo, valor_alvo, prazo, tipo="peso"):
    """Cria uma meta vinculada ao usuário."""

    if user_id is None:
        raise ValueError("O usuário é obrigatório.")

    titulo = (titulo or "").strip()

    if not titulo:
        raise ValueError("O título da meta é obrigatório.")

    if len(titulo) > 150:
        raise ValueError("O título deve ter até 150 caracteres.")

    try:
        valor_alvo = float(valor_alvo)
    except (TypeError, ValueError):
        raise ValueError("O valor-alvo deve ser numérico.")

    if not math.isfinite(valor_alvo) or valor_alvo <= 0:
        raise ValueError("O valor-alvo deve ser positivo.")

    if isinstance(prazo, datetime):
        data_prazo = prazo.date()
    else:
        try:
            data_prazo = datetime.strptime(
                str(prazo),
                "%Y-%m-%d"
            ).date()
        except (TypeError, ValueError):
            raise ValueError("Prazo inválido. Utilize AAAA-MM-DD.")

    if data_prazo < datetime.now().date():
        raise ValueError("O prazo não pode estar no passado.")

    tipo = (tipo or "peso").strip().lower()

    if tipo not in ("peso", "gordura"):
        raise ValueError("Tipo de meta inválido.")

    meta_id = uuid.uuid4().hex

    dados = {
        "meta_id": meta_id,
        "user_id": user_id,
        "titulo": titulo,
        "valor_alvo": valor_alvo,
        "prazo": data_prazo.isoformat(),
        "concluida": False,
        "data_criacao": firestore.SERVER_TIMESTAMP,
        "tipo": tipo,
    }

    db = obter_db()

    referencia = (
        db.collection(COLECAO_METAS)
        .document(meta_id)
    )

    referencia.set(dados)

    return _converter_meta(referencia.get())


def listar_metas(user_id):
    """Lista somente as metas pertencentes ao usuário."""

    if user_id is None:
        return []

    db = obter_db()

    documentos = (
        db.collection(COLECAO_METAS)
        .where(filter=FieldFilter("user_id", "==", user_id))
        .stream()
    )

    metas = [
        meta
        for documento in documentos
        if (meta := _converter_meta(documento)) is not None
    ]

    def ordenar_por_data(meta):
        data = meta.get("data_criacao")

        if isinstance(data, datetime):
            if data.tzinfo is None:
                data = data.replace(tzinfo=timezone.utc)

            return data.timestamp()

        return 0

    return sorted(
        metas,
        key=ordenar_por_data,
        reverse=True
    )


def buscar_meta_por_id(user_id, meta_id):
    """Busca uma meta e confirma se pertence ao usuário."""

    if user_id is None or not meta_id:
        return None

    db = obter_db()

    documento = (
        db.collection(COLECAO_METAS)
        .document(str(meta_id))
        .get()
    )

    meta = _converter_meta(documento)

    if meta is None:
        return None

    if str(meta.get("user_id")) != str(user_id):
        return None

    return meta


def editar_meta(user_id, meta_id, titulo, valor_alvo, prazo, tipo=None):
    """Edita uma meta pertencente ao usuário."""

    meta = buscar_meta_por_id(user_id, meta_id)

    if meta is None:
        return False

    titulo = (titulo or "").strip()

    if not titulo:
        raise ValueError("O título da meta é obrigatório.")

    if len(titulo) > 150:
        raise ValueError("O título deve ter até 150 caracteres.")

    try:
        valor_alvo = float(valor_alvo)
    except (TypeError, ValueError):
        raise ValueError("O valor-alvo deve ser numérico.")

    if not math.isfinite(valor_alvo) or valor_alvo <= 0:
        raise ValueError("O valor-alvo deve ser positivo.")

    try:
        data_prazo = datetime.strptime(
            str(prazo),
            "%Y-%m-%d"
        ).date()
    except (TypeError, ValueError):
        raise ValueError("Prazo inválido. Utilize AAAA-MM-DD.")

    if data_prazo < datetime.now().date():
        raise ValueError("O prazo não pode estar no passado.")

    atualizacoes = {
        "titulo": titulo,
        "valor_alvo": valor_alvo,
        "prazo": data_prazo.isoformat()
    }

    if tipo is not None:
        tipo = str(tipo).strip().lower()

        if tipo not in ("peso", "gordura"):
            raise ValueError("Tipo de meta inválido.")

        atualizacoes["tipo"] = tipo

    db = obter_db()

    db.collection(COLECAO_METAS).document(str(meta_id)).update(
        atualizacoes
    )

    return True


def alterar_status_meta(user_id, meta_id, concluida):
    """Altera o estado de conclusão de uma meta."""

    meta = buscar_meta_por_id(user_id, meta_id)

    if meta is None:
        return False

    if not isinstance(concluida, bool):
        raise ValueError("O estado da meta é inválido.")

    db = obter_db()

    db.collection(COLECAO_METAS).document(str(meta_id)).update({
        "concluida": concluida
    })

    return True


def excluir_meta(user_id, meta_id):
    """Exclui uma meta pertencente ao usuário."""

    meta = buscar_meta_por_id(user_id, meta_id)

    if meta is None:
        return False

    db = obter_db()

    db.collection(COLECAO_METAS).document(str(meta_id)).delete()

    return True
