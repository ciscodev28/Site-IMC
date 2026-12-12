import json
import os

import firebase_admin
from firebase_admin import credentials, firestore

from config.settings import BASE_DIR


def obter_db():
    """
    Inicializa o Firebase e retorna a conexão com o Firestore.
    Aceita credenciais em JSON ou o caminho de um arquivo JSON.
    """

    try:
        firebase_admin.get_app()

    except ValueError:
        credenciais_json = os.getenv("FIREBASE_CREDENTIALS_JSON")
        caminho_credenciais = os.getenv("FIREBASE_CREDENTIALS_PATH")

        if credenciais_json:
            dados_credenciais = json.loads(credenciais_json)
            credencial = credentials.Certificate(dados_credenciais)

        elif caminho_credenciais:
            if not os.path.isabs(caminho_credenciais):
                caminho_credenciais = os.path.join(
                    BASE_DIR,
                    caminho_credenciais
                )

            if not os.path.isfile(caminho_credenciais):
                raise FileNotFoundError(
                    "Arquivo de credenciais do Firebase não encontrado."
                )

            credencial = credentials.Certificate(caminho_credenciais)

        else:
            raise RuntimeError(
                "Configure FIREBASE_CREDENTIALS_JSON ou "
                "FIREBASE_CREDENTIALS_PATH no arquivo .env."
            )

        firebase_admin.initialize_app(credencial)

    return firestore.client()
