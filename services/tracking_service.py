import uuid
from google.cloud.firestore_v1.base_query import FieldFilter
from datetime import datetime, timezone
import math

from config.firebase_config import obter_db
from firebase_admin import firestore


COLECAO_HISTORICO = "historico_medidas"


def _converter_medida(documento):
    """Converte um documento do Firestore para um dicionário."""

    if not documento.exists:
        return None

    dados = documento.to_dict() or {}
    dados["historico_id"] = documento.id

    return dados



def registrar_medida(
    user_id,
    peso,
    altura,
    imc,
    classificacao_imc,
    idade=None,
    sexo=None,
    percentual_gordura=None,
    classificacao_gordura=None,
    periodicidade=None,
    url_foto=None,
    observacoes="",
    historico_id=None
):
    """Registra uma medida na coleção historico_medidas."""

    if user_id is None:
        raise ValueError("O usuário é obrigatório.")

    if not isinstance(url_foto, str) or not url_foto.strip():
        raise ValueError("A foto da medição é obrigatória.")

    observacoes = (observacoes or "").strip()

    if len(observacoes) > 1000:
        raise ValueError(
            "As observações devem ter no máximo 1000 caracteres."
        )

    valores = {
        "peso": peso,
        "altura": altura,
        "imc": imc
    }

    for campo, valor in valores.items():
        try:
            numero = float(valor)
        except (TypeError, ValueError):
            raise ValueError(f"O campo {campo} deve ser numérico.")

        if not math.isfinite(numero) or numero <= 0:
            raise ValueError(f"O campo {campo} deve ser positivo.")

        valores[campo] = numero

    if idade is not None:
        try:
            idade = int(idade)
        except (TypeError, ValueError):
            raise ValueError("Idade inválida.")

        if idade <= 0:
            raise ValueError("Idade inválida.")

    if sexo is not None:
        sexo = sexo.strip().lower()

        if sexo not in ("masculino", "feminino"):
            raise ValueError("Sexo inválido.")

    if percentual_gordura is not None:
        try:
            percentual_gordura = float(percentual_gordura)
        except (TypeError, ValueError):
            raise ValueError("Percentual de gordura inválido.")

        if not math.isfinite(percentual_gordura) or percentual_gordura < 0:
            raise ValueError("Percentual de gordura inválido.")

    periodicidades_permitidas = (
        "diaria",
        "semanal",
        "quinzenal",
        "mensal"
    )

    if periodicidade is not None:
        periodicidade = periodicidade.strip().lower()

        if periodicidade not in periodicidades_permitidas:
            raise ValueError("Periodicidade inválida.")

    if not classificacao_imc:
        raise ValueError("A classificação do IMC é obrigatória.")

    if historico_id is None:
        historico_id = uuid.uuid4().hex

    historico_id = str(historico_id).strip()

    if not historico_id:
        raise ValueError("Identificador do histórico inválido.")

    dados = {
        "user_id": user_id,
        "peso": valores["peso"],
        "altura": valores["altura"],
        "imc": valores["imc"],
        "idade": idade,
        "sexo": sexo,
        "classificacao_imc": classificacao_imc,
        "percentual_gordura": percentual_gordura,
        "classificacao_gordura": classificacao_gordura,
        "periodicidade": periodicidade,
        "url_foto": url_foto,
        "observacoes": observacoes,
        "data_registro": firestore.SERVER_TIMESTAMP,
        "historico_id": historico_id
    }

    db = obter_db()

    referencia = (
        db.collection(COLECAO_HISTORICO)
        .document(historico_id)
    )

    referencia.set(dados)

    return _converter_medida(referencia.get())


def listar_historico(user_id):
    """Lista somente o histórico pertencente ao usuário informado."""

    if user_id is None:
        return []

    db = obter_db()

    documentos = (
        db.collection(COLECAO_HISTORICO)
        .where(filter=FieldFilter("user_id", "==", user_id))
        .stream()
    )

    historico = [
        medida
        for documento in documentos
        if (medida := _converter_medida(documento)) is not None
    ]

    def ordenar_por_data(medida):
        data = medida.get("data_registro")

        if isinstance(data, datetime):
            if data.tzinfo is None:
                data = data.replace(tzinfo=timezone.utc)

            return data.timestamp()

        return 0

    return sorted(
        historico,
        key=ordenar_por_data,
        reverse=True
    )


def obter_dados_imc_mais_recente(user_id, historico=None):
    """Adapta a medida mais recente ao formato esperado pelo perfil."""

    if historico is None:
        historico = listar_historico(user_id)

    if not historico:
        return None

    medida = historico[0]
    data = medida.get("data_registro")

    if isinstance(data, datetime):
        data_formatada = data.strftime("%d/%m/%Y %H:%M")
    else:
        data_formatada = ""

    return {
        "peso": medida.get("peso"),
        "altura": medida.get("altura"),
        "idade": medida.get("idade"),
        "sexo": medida.get("sexo"),
        "imc": medida.get("imc"),
        "classificacao": medida.get("classificacao_imc"),
        "data_calculo": data_formatada
    }


def buscar_medida_por_id(user_id, historico_id):
    """Busca uma medida e confirma se ela pertence ao usuário."""

    if user_id is None or not historico_id:
        return None

    db = obter_db()

    documento = (
        db.collection(COLECAO_HISTORICO)
        .document(str(historico_id))
        .get()
    )

    medida = _converter_medida(documento)

    if medida is None:
        return None

    if str(medida.get("user_id")) != str(user_id):
        return None

    return medida
