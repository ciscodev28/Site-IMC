def calcular_imc(peso, altura):
    if peso <= 0 or altura <= 0:
        raise ValueError("Peso e altura devem ser positivos.")

    imc = peso / (altura ** 2)

    if imc < 18.5:
        classificacao = "Abaixo do peso"
    elif imc < 25:
        classificacao = "Normal"
    elif imc < 30:
        classificacao = "Sobrepeso"
    else:
        classificacao = "Obesidade"

    peso_minimo = 18.5 * (altura ** 2)
    peso_maximo = 24.9 * (altura ** 2)
    peso_sobrepeso = 25 * (altura ** 2)
    peso_obesidade = 30 * (altura ** 2)

    imc_minimo_barra = 15
    imc_maximo_barra = 35

    if imc <= imc_minimo_barra:
        posicao_barra = 0
    elif imc >= imc_maximo_barra:
        posicao_barra = 100
    else:
        posicao_barra = (
            (imc - imc_minimo_barra)
            / (imc_maximo_barra - imc_minimo_barra)
        ) * 100

    return {
        "imc": imc,
        "classificacao": classificacao,
        "peso_minimo": peso_minimo,
        "peso_maximo": peso_maximo,
        "peso_sobrepeso": peso_sobrepeso,
        "peso_obesidade": peso_obesidade,
        "posicao_barra": posicao_barra
    }


def calcular_gordura_corporal(imc, idade, sexo):
    if idade is None or idade <= 0:
        return None

    if sexo not in ("masculino", "feminino"):
        return None

    sexo_valor = 1 if sexo == "masculino" else 0

    percentual = (
        1.20 * imc
        + 0.23 * idade
        - 10.8 * sexo_valor
        - 5.4
    )

    if sexo == "masculino":
        if percentual < 6:
            classificacao = "Essencial"
        elif percentual < 14:
            classificacao = "Atletico"
        elif percentual < 18:
            classificacao = "Fitness"
        elif percentual < 25:
            classificacao = "Aceitavel"
        else:
            classificacao = "Acima da faixa de referencia"
    else:
        if percentual < 14:
            classificacao = "Essencial"
        elif percentual < 21:
            classificacao = "Atletico"
        elif percentual < 25:
            classificacao = "Fitness"
        elif percentual < 32:
            classificacao = "Aceitavel"
        else:
            classificacao = "Acima da faixa de referencia"

    return {
        "percentual_gordura": percentual,
        "classificacao_gordura": classificacao
    }


def obter_recomendacao(classificacao):
    recomendacoes = {
        "Abaixo do peso": (
            "Os resultados de IMC sao apenas indicadores gerais. "
            "Procure orientacao de um profissional de saude para "
            "interpretar seus dados individualmente."
        ),
        "Normal": (
            "O IMC e um indicador geral e nao substitui uma avaliacao "
            "individual feita por um profissional de saude."
        ),
        "Sobrepeso": (
            "O IMC isolado nao determina o estado de saude. "
            "Uma avaliacao profissional considera outros fatores."
        ),
        "Obesidade": (
            "O IMC isolado nao estabelece um diagnostico. "
            "Procure orientacao profissional para uma avaliacao individual."
        )
    }

    return recomendacoes[classificacao]
