
import os
import tempfile
import tempfile
import uuid
import math

from routes.user_routes import registrar_rotas as registrar_rotas_user
from flask import (
    Flask, render_template, request, redirect,
    url_for, session, flash, abort
)

from flask_wtf.csrf import CSRFProtect

from werkzeug.utils import secure_filename

from dotenv import load_dotenv

from services.saude_service import (
    calcular_imc,
    calcular_gordura_corporal,
    obter_recomendacao
)

from services.auth_service import buscar_usuario_por_id

from services.tracking_service import registrar_medida



from routes.auth_routes import registrar_rotas as registrar_rotas_auth
from routes.public_routes import registrar_rotas as registrar_rotas_public
from routes.admin_routes import registrar_rotas as registrar_rotas_admin


# ============================================================
# CONFIGURACOES
# ============================================================

load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY")

if not app.secret_key:
    raise RuntimeError(
        "Configure uma SECRET_KEY forte no arquivo .env"
    )

csrf = CSRFProtect(app)



from config.settings import (
    ARQUIVO_BANCO,
    FOTO_PADRAO,
    UPLOAD_FOLDER,
    UPLOAD_EVOLUCAO_FOLDER,
    EXTENSOES_PERMITIDAS,
    MAX_CONTENT_LENGTH
)

app.config["MAX_CONTENT_LENGTH"] = MAX_CONTENT_LENGTH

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
# FUNCAO PARA SALVAR FOTO DE PERFIL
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

    caminho = os.path.join(
        UPLOAD_FOLDER,
        nome_arquivo
    )

    arquivo.save(caminho)

    return f"static/uploads/{nome_arquivo}"


# ============================================================
# FUNCAO PARA SALVAR FOTO DE EVOLUCAO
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

    pasta_usuario = os.path.join(
        UPLOAD_EVOLUCAO_FOLDER,
        secure_filename(str(user_id))
    )

    os.makedirs(pasta_usuario, exist_ok=True)

    nome_arquivo = f"{historico_id}.{extensao}"

    caminho = os.path.join(
        pasta_usuario,
        nome_arquivo
    )

    arquivo.save(caminho)

    return os.path.join(
        "static",
        "uploads",
        "evolucao",
        secure_filename(str(user_id)),
        nome_arquivo
    ).replace("\\", "/")


# ============================================================
# PAGINAS PUBLICAS
# ============================================================

registrar_rotas_auth(app, salvar_foto_perfil)

registrar_rotas_public(
    app,
    calcular_imc,
    calcular_gordura_corporal,
    obter_recomendacao
)

registrar_rotas_user(
    app,
    FOTO_PADRAO,
    salvar_foto_perfil,
    salvar_foto_evolucao
)
registrar_rotas_admin(
    app,
    salvar_foto_perfil
)


# ============================================================
# CALCULADORA DE IMC E REGISTRO DE HISTORICO
# ============================================================

def processar_calculo_imc(
    peso,
    altura,
    idade=None,
    sexo=None,
    periodicidade=None,
    observacoes="",
    arquivo_foto=None
):

    # Validar peso e altura.
    try:
        peso = float(peso)
        altura = float(altura)
    except (ValueError, TypeError):
        abort(400)

    if not math.isfinite(peso) or not math.isfinite(altura):
        abort(400)

    if peso <= 0 or altura <= 0:
        abort(400)

    # Validar idade.
    if idade in ("", None):
        idade = None
    else:
        try:
            idade = int(idade)
        except (ValueError, TypeError):
            abort(400)

        if idade <= 0:
            abort(400)

    # Validar sexo.
    if sexo in ("", None):
        sexo = None
    else:
        sexo = sexo.strip().lower()

        if sexo not in ("masculino", "feminino"):
            abort(400)

    # Validar periodicidade.
    periodicidades_permitidas = (
        "diaria",
        "semanal",
        "quinzenal",
        "mensal"
    )

    if periodicidade in ("", None):
        periodicidade = None
    else:
        periodicidade = periodicidade.strip().lower()

        if periodicidade not in periodicidades_permitidas:
            abort(400)

    # Validar observacoes.
    observacoes = (observacoes or "").strip()

    if len(observacoes) > 1000:
        abort(400)

    # Calcular IMC.
    resultado = calcular_imc(peso, altura)

    imc_calculado = resultado["imc"]
    classificacao = resultado["classificacao"]

    gordura = calcular_gordura_corporal(
        imc_calculado,
        idade,
        sexo
    )

    percentual_gordura = None
    classificacao_gordura = None

    if gordura is not None:
        percentual_gordura = gordura["percentual_gordura"]
        classificacao_gordura = gordura["classificacao_gordura"]

    recomendacao = obter_recomendacao(classificacao)

    # Verificar usuario autenticado.
    usuario_id = session.get("user_id")

    if usuario_id is not None:

        usuario = buscar_usuario_por_id(usuario_id)

        if usuario is None or usuario.get("excluido", False):
            session.clear()
            usuario_id = None

    # Registrar medida somente para usuario ativo.
    if usuario_id is not None:

        caminho_foto = None
        historico_id = uuid.uuid4().hex

        try:

            if arquivo_foto and arquivo_foto.filename:

                caminho_foto = salvar_foto_evolucao(
                    arquivo_foto,
                    usuario_id,
                    historico_id
                )

            registrar_medida(
                user_id=usuario_id,
                peso=peso,
                altura=altura,
                idade=idade,
                sexo=sexo,
                imc=imc_calculado,
                classificacao_imc=classificacao,
                percentual_gordura=percentual_gordura,
                classificacao_gordura=classificacao_gordura,
                periodicidade=periodicidade,
                url_foto=caminho_foto,
                observacoes=observacoes,
                historico_id=historico_id
            )

        except Exception as erro:

            # Remover foto caso o registro no Firebase falhe.
            if caminho_foto:

                caminho_completo = os.path.join(
                    os.path.dirname(os.path.abspath(__file__)),
                    caminho_foto
                )

                if os.path.exists(caminho_completo):
                    os.remove(caminho_completo)

            if isinstance(erro, ValueError):

                flash(str(erro), "error")

                return redirect(url_for("inicio"))

            raise

    return render_template(
        "imc.html",
        peso=peso,
        altura=altura,
        idade=idade,
        sexo=sexo,
        imc=imc_calculado,
        classificacao=classificacao,
        peso_minimo=resultado["peso_minimo"],
        peso_maximo=resultado["peso_maximo"],
        peso_sobrepeso=resultado["peso_sobrepeso"],
        peso_obesidade=resultado["peso_obesidade"],
        posicao_barra=resultado["posicao_barra"],
        percentual_gordura=percentual_gordura,
        classificacao_gordura=classificacao_gordura,
        recomendacao=recomendacao
    )


# ============================================================
# ROTAS DA CALCULADORA
# ============================================================

@app.route("/imc/<peso>/<altura>")
def imc(peso, altura):

    return processar_calculo_imc(
        peso=peso,
        altura=altura,
        idade=request.args.get("idade", type=int),
        sexo=request.args.get("sexo"),
        periodicidade=request.args.get("periodicidade"),
        observacoes=request.args.get("observacoes", "")
    )


@app.route("/calcular-imc", methods=["POST"])
def calcular_imc_formulario():

    return processar_calculo_imc(
        peso=request.form.get("peso"),
        altura=request.form.get("altura"),
        idade=request.form.get("idade", type=int),
        sexo=request.form.get("sexo"),
        periodicidade=request.form.get("periodicidade"),
        observacoes=request.form.get("observacoes", ""),
        arquivo_foto=request.files.get("foto_evolucao")
    )


@app.route("/imc-novo", methods=["GET", "POST"])
def imc_novo():

    dados = request.values

    peso = dados.get("peso")
    altura = dados.get("altura")

    if not peso or not altura:
        abort(400)

    if request.method == "POST":

        return processar_calculo_imc(
            peso=peso,
            altura=altura,
            idade=dados.get("idade", type=int),
            sexo=dados.get("sexo"),
            periodicidade=dados.get("periodicidade"),
            observacoes=dados.get("observacoes", ""),
            arquivo_foto=request.files.get("foto_evolucao")
        )

    return redirect(
        url_for(
            "imc",
            peso=peso,
            altura=altura,
            idade=dados.get("idade"),
            sexo=dados.get("sexo"),
            periodicidade=dados.get("periodicidade"),
            observacoes=dados.get("observacoes", "")
        )
    )


# ============================================================
# EXECUCAO
# ============================================================

if __name__ == "__main__":
    app.run(debug=True)