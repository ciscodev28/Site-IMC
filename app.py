
import os
import json
import tempfile
import uuid
import math

from flask import (
    Flask, render_template, request, redirect,
    url_for, session, flash, abort, jsonify
)

from flask_wtf.csrf import CSRFProtect

from werkzeug.utils import secure_filename

from dotenv import load_dotenv

from services.saude_service import (
    calcular_imc,
    calcular_gordura_corporal,
    obter_recomendacao
)

from services.auth_service import (
    buscar_usuario_por_id,
    buscar_usuario_por_email,
    listar_usuarios,
    contar_administradores_ativos,
    criar_usuario,
    verificar_senha,
    editar_usuario,
    excluir_usuario,
    reativar_usuario
)

from services.tracking_service import (
    registrar_medida,
    listar_historico,
    obter_dados_imc_mais_recente
)

from services.metas_service import (
    criar_meta,
    listar_metas,
    buscar_meta_por_id,
    editar_meta,
    alterar_status_meta,
    excluir_meta
)

from utils.decorators import (
    login_required,
    admin_required
)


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

@app.route("/")
def inicio():

    return render_template("index.html")


@app.route("/sobre")
def sobre():

    return render_template("sobre.html")


# ============================================================
# CALCULADORA PUBLICA DE SAUDE
# ============================================================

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


# ============================================================
# CADASTRO
# ============================================================

@app.route("/cadastro", methods=["GET", "POST"])
def cadastro():

    if request.method == "POST":

        nome = request.form.get("nome", "").strip()
        email = request.form.get("email", "").strip().lower()
        senha = request.form.get("senha", "")
        confirmar_senha = request.form.get("confirmar_senha", "")

        idade = request.form.get("idade", "")
        sexo = request.form.get("sexo", "").strip().lower()
        altura = request.form.get("altura", "")

        if senha != confirmar_senha:

            return render_template(
                "register.html",
                mensagem_erro="As senhas não coincidem",
                nome=nome,
                email=email
            )

        arquivo_foto = request.files.get("foto_perfil")

        try:
            foto = salvar_foto_perfil(arquivo_foto)

            criar_usuario(
                nome,
                email,
                senha,
                funcao="comum",
                foto_perfil=foto,
                idade=idade,
                sexo=sexo,
                altura=altura
            )

            flash(
                "Cadastro realizado com sucesso! Faça seu login.",
                "success"
            )

            return redirect(url_for("login"))

        except ValueError as erro:
            return render_template(
                "register.html",
                mensagem_erro=str(erro),
                nome=nome,
                email=email
            )

    return render_template("register.html")


# ============================================================
# LOGIN E LOGOUT
# ============================================================

@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        email = request.form.get("email", "").strip().lower()
        senha = request.form.get("senha", "")

        usuario = buscar_usuario_por_email(email)

        if not verificar_senha(usuario, senha):

            return render_template(
                "login.html",
                mensagem_erro="E-mail ou senha incorretos.",
                email=email
            )

        session.clear()
        session["user_id"] = usuario["id"]
        session["nome"] = usuario["nome"]
        session["email"] = usuario["email"]
        session["role"] = usuario["funcao"]
        session["funcao"] = usuario["funcao"]

        flash("Login realizado com sucesso!", "success")

        return redirect(url_for("inicio"))

    return render_template("login.html")


@app.route("/logout")
def logout():

    session.clear()

    flash("Voce saiu da sua conta.", "success")

    return redirect(url_for("login"))


# ============================================================
# DASHBOARD DO USUARIO
# ============================================================

@app.route("/dashboard")
@login_required
def dashboard():

    usuario_id = session["user_id"]

    usuario = buscar_usuario_por_id(usuario_id)
    historico = listar_historico(usuario_id)
    metas = listar_metas(usuario_id)

    for item in historico:

        data = item.get("data_registro")

        if hasattr(data, "strftime"):
            item["data_formatada"] = data.strftime("%d/%m/%Y %H:%M")
        else:
            item["data_formatada"] = "Data não disponível"

    historico_grafico = list(reversed(historico))

    dados_grafico = {
        "labels": [
            item.get("data_formatada", "")
            for item in historico_grafico
        ],
        "pesos": [
            item.get("peso")
            for item in historico_grafico
        ],
        "gorduras": [
            item.get("percentual_gordura")
            for item in historico_grafico
        ],
        "metas": [
            {
                "titulo": meta.get("titulo"),
                "tipo": meta.get("tipo", "peso"),
                "valor_alvo": meta.get("valor_alvo"),
                "concluida": meta.get("concluida", False)
            }
            for meta in metas
        ]
    }

    return render_template(
        "dashboard.html",
        usuario=usuario,
        historico=historico,
        metas=metas,
        dados_grafico=dados_grafico
    )
@app.route("/registrar-medida", methods=["POST"])
@login_required
def registrar_medida_rota():

    usuario_id = session["user_id"]
    usuario = buscar_usuario_por_id(usuario_id)

    peso = request.form.get("peso", "")
    altura = request.form.get("altura", "")
    periodicidade = request.form.get("periodicidade", "")
    observacoes = request.form.get("observacoes", "")

    arquivo_foto = request.files.get("foto_evolucao")

    # A foto é obrigatória nesta funcionalidade.
    if not arquivo_foto or not arquivo_foto.filename:
        flash("Envie uma foto para registrar a medição.", "error")
        return redirect(url_for("dashboard"))

    try:

        peso = float(peso)
        altura = float(altura)

        if not math.isfinite(peso) or not math.isfinite(altura):
            raise ValueError("Informe valores numéricos válidos.")

        if peso <= 0 or altura <= 0:
            raise ValueError("Peso e altura devem ser positivos.")

        periodicidades_permitidas = (
            "diaria",
            "semanal",
            "quinzenal",
            "mensal"
        )

        if periodicidade not in periodicidades_permitidas:
            raise ValueError("Selecione uma periodicidade válida.")

        idade = usuario.get("idade")
        sexo = usuario.get("sexo")

        resultado = calcular_imc(peso, altura)

        imc_calculado = resultado["imc"]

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

        # Gerar identificador antes de salvar a foto.
        historico_id = uuid.uuid4().hex

        caminho_foto = salvar_foto_evolucao(
            arquivo_foto,
            usuario_id,
            historico_id
        )

        if not caminho_foto:
            raise ValueError("Não foi possível salvar a foto.")

        try:

            registrar_medida(
                user_id=usuario_id,
                peso=peso,
                altura=altura,
                imc=imc_calculado,
                classificacao_imc=resultado["classificacao"],
                idade=idade,
                sexo=sexo,
                percentual_gordura=percentual_gordura,
                classificacao_gordura=classificacao_gordura,
                periodicidade=periodicidade,
                url_foto=caminho_foto,
                observacoes=observacoes,
                historico_id=historico_id
            )

        except Exception:
            caminho_completo = os.path.join(
                os.path.dirname(os.path.abspath(__file__)),
                caminho_foto
            )

            if os.path.exists(caminho_completo):
                os.remove(caminho_completo)

            raise

        flash("Medição registrada com sucesso!", "success")

    except ValueError as erro:

        flash(str(erro), "error")

    return redirect(url_for("dashboard"))


# ============================================================
# ROTAS DE METAS
# ============================================================


# ============================================================
# ROTAS DE METAS
# ============================================================

@app.route("/metas/criar", methods=["POST"])
@login_required
def criar_meta_rota():

    try:
        criar_meta(
            user_id=session["user_id"],
            titulo=request.form.get("titulo"),
            valor_alvo=request.form.get("valor_alvo"),
            prazo=request.form.get("prazo"),
            tipo=request.form.get("tipo", "peso")
        )

        flash("Meta criada com sucesso!", "success")

    except ValueError as erro:
        flash(str(erro), "error")

    return redirect(url_for("dashboard"))


@app.route("/metas/<meta_id>/editar", methods=["POST"])
@login_required
def editar_meta_rota(meta_id):

    try:
        resultado = editar_meta(
            user_id=session["user_id"],
            meta_id=meta_id,
            titulo=request.form.get("titulo"),
            valor_alvo=request.form.get("valor_alvo"),
            prazo=request.form.get("prazo"),
            tipo=request.form.get("tipo")
        )

        if resultado:
            flash("Meta atualizada com sucesso!", "success")
        else:
            flash("Meta não encontrada.", "error")

    except ValueError as erro:
        flash(str(erro), "error")

    return redirect(url_for("dashboard"))


@app.route("/metas/<meta_id>/status", methods=["POST"])
@login_required
def alterar_status_meta_rota(meta_id):

    valor = request.form.get("concluida", "false")
    concluida = valor.strip().lower() == "true"

    resultado = alterar_status_meta(
        session["user_id"],
        meta_id,
        concluida
    )

    if resultado:
        flash("Situação da meta atualizada.", "success")
    else:
        flash("Meta não encontrada.", "error")

    return redirect(url_for("dashboard"))


@app.route("/metas/<meta_id>/excluir", methods=["POST"])
@login_required
def excluir_meta_rota(meta_id):

    resultado = excluir_meta(
        session["user_id"],
        meta_id
    )

    if resultado:
        flash("Meta excluída.", "success")
    else:
        flash("Meta não encontrada.", "error")

    return redirect(url_for("dashboard"))


# ============================================================
# PERFIL E EDICAO DA PROPRIA CONTA
# ============================================================

@app.route("/profile")
@login_required
def perfil():

    usuario = buscar_usuario_por_id(session["user_id"])

    return render_template(
        "profile.html",
        usuario=usuario,
        nome=usuario["nome"],
        email=usuario["email"],
        funcao=usuario["funcao"],
        foto_perfil=usuario.get("foto_perfil", FOTO_PADRAO),
        data_cadastro=usuario.get("data_cadastro"),
        dados_imc=obter_dados_imc_mais_recente(session["user_id"]),
        historico=listar_historico(session["user_id"]),
        metas=listar_metas(session["user_id"])
    )


@app.route("/editar-perfil", methods=["GET", "POST"])
@login_required
def editar_perfil():

    usuario_id = session["user_id"]
    usuario = buscar_usuario_por_id(usuario_id)

    if request.method == "POST":

        nome = request.form.get("nome", "")
        email = request.form.get("email", "")
        senha = request.form.get("senha", "")

        arquivo_foto = request.files.get("foto_perfil")

        try:

            foto = None

            if arquivo_foto and arquivo_foto.filename:
                foto = salvar_foto_perfil(arquivo_foto)

            editar_usuario(
                usuario_id,
                nome,
                email,
                senha,
                foto_perfil=foto
            )

            usuario_atualizado = buscar_usuario_por_id(usuario_id)
            session["email"] = usuario_atualizado["email"]
            session["nome"] = usuario_atualizado["nome"]

            flash("Perfil atualizado com sucesso!", "success")

            return redirect(url_for("perfil"))

        except ValueError as erro:

            usuario = buscar_usuario_por_id(usuario_id)

            return render_template(
                "edit-user.html",
                usuario=usuario,
                mensagem_erro=str(erro),
                admin_editando=False
            )

    return render_template(
        "edit-user.html",
        usuario=usuario,
        admin_editando=False
    )


@app.route("/excluir-conta", methods=["POST"])
@login_required
def excluir_propria_conta():

    usuario_id = session["user_id"]

    try:

        if excluir_usuario(usuario_id):

            session.clear()

            flash("Sua conta foi desativada.", "success")

            return redirect(url_for("inicio"))

        flash("Nao foi possivel desativar sua conta.", "error")

        return redirect(url_for("perfil"))

    except ValueError as erro:

        flash(str(erro), "error")

        return redirect(url_for("perfil"))


# ============================================================
# PAINEL E GERENCIAMENTO ADMINISTRATIVO
# ============================================================

@app.route("/admin/painel")
@admin_required
def painel_admin():

    usuarios = listar_usuarios()

    total = len(usuarios)
    ativos = sum(1 for u in usuarios if not u["excluido"])
    excluidos = total - ativos

    administradores = sum(
        1 for u in usuarios
        if u["funcao"] == "admin" and not u["excluido"]
    )

    estatisticas = {
        "total": total,
        "ativos": ativos,
        "excluidos": excluidos,
        "administradores": administradores
    }

    return render_template(
        "painel-adm.html",
        usuarios=usuarios,
        estatisticas=estatisticas
    )


@app.route("/admin/criar-usuario", methods=["POST"])
@admin_required
def rota_criar_usuario_admin():

    nome = request.form.get("nome", "")
    email = request.form.get("email", "")
    senha = request.form.get("senha", "")
    funcao = request.form.get("funcao", "comum")

    try:

        criar_usuario(nome, email, senha, funcao=funcao)

        flash("Usuario criado com sucesso.", "success")

    except ValueError as erro:

        flash(str(erro), "error")

    return redirect(url_for("painel_admin"))


@app.route(
    "/admin/editar-usuario/<int:usuario_id>",
    methods=["GET", "POST"]
)
@admin_required
def rota_editar_usuario_admin(usuario_id):

    usuario = buscar_usuario_por_id(usuario_id)

    if usuario is None or usuario.get("excluido", False):
        abort(404)

    if request.method == "POST":

        nome = request.form.get("nome", "").strip()
        email = request.form.get("email", "").strip().lower()
        senha = request.form.get("senha", "")
        idade = request.form.get("idade", "")
        sexo = request.form.get("sexo", "").strip().lower()
        altura = request.form.get("altura", "")
        nova_funcao = request.form.get("funcao", usuario["funcao"])

        arquivo_foto = request.files.get("foto_perfil")

        try:

            foto = None

            if arquivo_foto and arquivo_foto.filename:
                foto = salvar_foto_perfil(arquivo_foto)

                editar_usuario(
                usuario_id,
                nome,
                email,
                senha,
                foto_perfil=foto,
                idade=idade,
                sexo=sexo,
                altura=altura,
                funcao=nova_funcao,
                administrador_atual_id=session["user_id"]
            )

            flash("Usuario atualizado com sucesso.", "success")

            return redirect(url_for("painel_admin"))

        except ValueError as erro:

            usuario = buscar_usuario_por_id(usuario_id)

            return render_template(
                "edit-user.html",
                usuario=usuario,
                mensagem_erro=str(erro),
                admin_editando=True
            )

    return render_template(
        "edit-user.html",
        usuario=usuario,
        admin_editando=True
    )
@app.route(
    "/admin/excluir-usuario/<int:usuario_id>",
    methods=["POST"]
)
@admin_required
def rota_excluir_usuario(usuario_id):

    if session["user_id"] == usuario_id:

        flash(
            "Use a opcao de desativar propria conta para encerrar sua conta.",
            "error"
        )

        return redirect(url_for("painel_admin"))

    try:

        if excluir_usuario(usuario_id):
            flash("Usuario desativado com sucesso.", "success")
        else:
            flash("Usuario nao encontrado ou ja desativado.", "error")

    except ValueError as erro:

        flash(str(erro), "error")

    return redirect(url_for("painel_admin"))


@app.route(
    "/admin/reativar-usuario/<int:usuario_id>",
    methods=["POST"]
)
@admin_required
def rota_reativar_usuario(usuario_id):

    if reativar_usuario(usuario_id):
        flash("Usuario reativado com sucesso.", "success")
    else:
        flash("Usuario nao encontrado ou ja esta ativo.", "error")

    return redirect(url_for("painel_admin"))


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