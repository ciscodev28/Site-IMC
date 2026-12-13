from flask import (
    render_template,
    request,
    redirect,
    url_for,
    flash
)


def registrar_rotas(
    app,
    calcular_imc,
    calcular_gordura_corporal,
    obter_recomendacao
):

    @app.route("/")
    def inicio():
        return render_template("index.html")

    @app.route("/sobre")
    def sobre():
        return render_template("sobre.html")

    @app.route("/calcular-publico", methods=["POST"])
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
            return redirect(url_for("inicio"))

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
