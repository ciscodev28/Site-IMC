import math
from flask import (
    Blueprint,
    render_template,
    request,
    redirect,
    url_for,
    flash,
    abort
)

from services.saude_service import (
    calcular_imc,
    calcular_gordura_corporal,
    obter_recomendacao
)


public_bp = Blueprint("public", __name__)


def processar_calculo_imc(
    peso,
    altura,
    idade=None,
    sexo=None,
    periodicidade=None,
    observacoes=""
):
    try:
        peso = float(peso)
        altura = float(altura)
    except (ValueError, TypeError):
        abort(400)

    if not math.isfinite(peso) or not math.isfinite(altura):
        abort(400)

    if peso <= 0 or altura <= 0:
        abort(400)

    if idade in ("", None):
        idade = None
    else:
        try:
            idade = int(idade)
        except (ValueError, TypeError):
            abort(400)

        if idade <= 0:
            abort(400)

    if sexo in ("", None):
        sexo = None
    else:
        sexo = sexo.strip().lower()

        if sexo not in ("masculino", "feminino"):
            abort(400)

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

    observacoes = (observacoes or "").strip()

    if len(observacoes) > 1000:
        abort(400)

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


@public_bp.route("/")
def inicio():
    return render_template("index.html")


@public_bp.route("/sobre")
def sobre():
    return render_template("sobre.html")


@public_bp.route("/calcular-publico", methods=["POST"])
def calcular_publico():
    try:
        peso = float(request.form.get("peso", ""))
        altura = float(request.form.get("altura", ""))
        idade = int(request.form.get("idade", ""))
        sexo = request.form.get("sexo", "")

        if peso <= 0 or altura <= 0 or idade <= 0:
            raise ValueError

        if sexo not in ("masculino", "feminino"):
            raise ValueError

    except (ValueError, TypeError):
        flash("Preencha todos os campos corretamente.", "error")
        return redirect(url_for("public.inicio"))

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


@public_bp.route("/imc/<peso>/<altura>")
def imc(peso, altura):
    return processar_calculo_imc(
        peso=peso,
        altura=altura,
        idade=request.args.get("idade", type=int),
        sexo=request.args.get("sexo"),
        periodicidade=request.args.get("periodicidade"),
        observacoes=request.args.get("observacoes", "")
    )


@public_bp.route("/calcular-imc", methods=["POST"])
def calcular_imc_formulario():
    return processar_calculo_imc(
        peso=request.form.get("peso"),
        altura=request.form.get("altura"),
        idade=request.form.get("idade", type=int),
        sexo=request.form.get("sexo"),
        periodicidade=request.form.get("periodicidade"),
        observacoes=request.form.get("observacoes", "")
    )


@public_bp.route("/imc-novo", methods=["GET", "POST"])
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
            observacoes=dados.get("observacoes", "")
        )

    return redirect(
        url_for(
            "public.imc",
            peso=peso,
            altura=altura,
            idade=dados.get("idade"),
            sexo=dados.get("sexo"),
            periodicidade=dados.get("periodicidade"),
            observacoes=dados.get("observacoes", "")
        )
    )
