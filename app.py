
import os
import json
import tempfile
import uuid
import math

from werkzeug.utils import secure_filename
from datetime import datetime
from functools import wraps

from flask import (
    Flask, render_template, request, redirect,
    url_for, session, flash, abort
)

from werkzeug.security import (
    generate_password_hash,
    check_password_hash
)

from dotenv import load_dotenv

from services.saude_service import (
    calcular_imc,
    calcular_gordura_corporal,
    obter_recomendacao
)


# ============================================================
from services.auth_service import (
    inicializar_banco,
    carregar_usuarios,
    salvar_usuarios,
    buscar_usuario_por_id,
    buscar_usuario_por_email,
    listar_usuarios,
    contar_administradores_ativos,
    criar_usuario,
    verificar_senha,
    editar_usuario,
    alterar_funcao_usuario,
    excluir_usuario,
    reativar_usuario
)

from utils.decorators import (
    login_required,
    admin_required
)

# CONFIG
load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY")

if not app.secret_key:
    raise RuntimeError("Configure uma SECRET_KEY forte no arquivo .env")

from config.settings import (
    ARQUIVO_BANCO,
    FOTO_PADRAO,
    UPLOAD_FOLDER,
    EXTENSOES_PERMITIDAS,
    MAX_CONTENT_LENGTH
)

app.config["MAX_CONTENT_LENGTH"] = MAX_CONTENT_LENGTH
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

def salvar_foto_perfil(arquivo):

    if not arquivo or not arquivo.filename:
        return None

    nome_original = secure_filename(arquivo.filename)

    if "." not in nome_original:
        raise ValueError("Arquivo de imagem inválido.")

    extensao = nome_original.rsplit(".", 1)[1].lower()

    if extensao not in EXTENSOES_PERMITIDAS:
        raise ValueError("Formato de imagem não permitido.")

    nome_arquivo = f"{uuid.uuid4().hex}.{extensao}"

    caminho = os.path.join(
        UPLOAD_FOLDER,
        nome_arquivo
    )

    arquivo.save(caminho)

    return f"static/uploads/{nome_arquivo}"


# ============================================================
# PERSISTENCIA DE DADOS
# ============================================================







inicializar_banco()


# ============================================================
# FUNCOES AUXILIARES DE USUARIOS
# ============================================================

















# ============================================================
# DECORADORES DE AUTENTICACAO E AUTORIZACAO
# ============================================================





# ============================================================
# PAGINAS PUBLICAS
# ============================================================

@app.route("/")
def inicio():
    return render_template("index.html")


@app.route("/sobre")
def sobre():
    return render_template("about.html")


@app.route("/cadastro", methods=["GET", "POST"])
def cadastro():

    if request.method == "POST":

        nome = request.form.get("nome", "")
        email = request.form.get("email", "")
        senha = request.form.get("senha", "")
        confirmar_senha = request.form.get("confirmar_senha", "")
        arquivo_foto = request.files.get("foto_perfil")

        if senha != confirmar_senha:

            return render_template(
                "register.html",
                mensagem_erro="As senhas não coincidem",
                nome=nome,
                email=email
            )

        # Cadastro publico nunca permite escolher funcao admin.
        try:

            foto = salvar_foto_perfil(arquivo_foto)

            criar_usuario(
                nome,
                email,
                senha,
                funcao="comum",
                foto_perfil=foto
            )

            flash(
                "Cadastro realizado com sucesso! Faca seu login.",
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


@app.route("/login", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        email = request.form.get("email", "").strip().lower()
        senha = request.form.get("senha", "")

        usuarios = carregar_usuarios()

        usuario = next(
            (
                u for u in usuarios
                if u.get("email", "").strip().lower() == email
            ),
            None
        )

        if (
            usuario is None
            or usuario.get("excluido", False)
            or not check_password_hash(usuario.get("senha_hash", ""), senha)
        ):

            return render_template(
                "login.html",
                mensagem_erro="E-mail ou senha incorretos.",
                email=email
            )

        session.clear()
        session["user_id"] = usuario["id"]
        session["email"] = usuario["email"]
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
# PERFIL E EDICAO DA PROPRIA CONTA
# ============================================================

@app.route("/profile")
@login_required
def perfil():

    usuario = buscar_usuario_por_id(session["user_id"])

    return render_template(
        "profile.html",
        nome=usuario["nome"],
        email=usuario["email"],
        funcao=usuario["funcao"],
        foto_perfil=usuario.get("foto_perfil", FOTO_PADRAO),
        data_cadastro=usuario.get("data_cadastro"),
        dados_imc = usuario.get("dados_imc")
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

        nome = request.form.get("nome", "")
        email = request.form.get("email", "")
        senha = request.form.get("senha", "")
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
                foto_perfil=foto
            )

            alterar_funcao_usuario(
                usuario_id,
                nova_funcao,
                session["user_id"]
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
# ROTAS DE EXEMPLO DO PROJETO
# ============================================================

@app.route("/math/<op>/<a>/<b>")
def math(op, a, b):

    try:
        a = float(a)
        b = float(b)

    except ValueError:
        abort(400)

    if op == "soma":

        resultado = a + b
        nome_operacao = "Soma"
        simbolo = "+"

    elif op == "subtracao":

        resultado = a - b
        nome_operacao = "Subtracao"
        simbolo = "-"

    elif op == "multiplicacao":

        resultado = a * b
        nome_operacao = "Multiplicacao"
        simbolo = "x"

    elif op == "divisao":

        nome_operacao = "Divisao"
        simbolo = "÷"

        if b == 0:
            resultado = "Nao e possivel dividir por zero."
        else:
            resultado = a / b

    else:
        return "Operacao invalida.", 400

    return render_template(
        "math.html",
        a=a,
        b=b,
        resultado=resultado,
        nome_operacao=nome_operacao,
        simbolo=simbolo
    )


@app.route("/imc/<peso>/<altura>")
def imc(peso, altura):

    try:
        peso = float(peso)
        altura = float(altura)
    except ValueError:
        abort(400)

    if peso <= 0 or altura <= 0:
        abort(400)

    idade = request.args.get("idade", type=int)
    sexo = request.args.get("sexo")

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

    usuario_id = session.get("user_id")

    if usuario_id is not None:
        usuarios = carregar_usuarios()

        usuario = next(
            (
                u for u in usuarios
                if u.get("id") == usuario_id
                and not u.get("excluido", False)
            ),
            None
        )

        if usuario is not None:
            usuario["dados_imc"] = {
                "peso": peso,
                "altura": altura,
                "idade": idade,
                "sexo": sexo,
                "imc": round(imc_calculado, 2),
                "classificacao": classificacao,
                "data_calculo": datetime.now().strftime(
                    "%d/%m/%Y %H:%M"
                )
            }

            salvar_usuarios(usuarios)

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


@app.route("/imc-novo")
def imc_novo():

    peso = request.args.get("peso")
    altura = request.args.get("altura")
    idade = request.args.get("idade")
    sexo = request.args.get("sexo")

    if not peso or not altura:
        abort(400)

    return redirect(
        url_for(
            "imc",
            peso=peso,
            altura=altura,
            idade=idade,
            sexo=sexo
        )
    )


# ============================================================
# EXECUCAO
# ============================================================

if __name__ == "__main__":
    app.run(debug=True)
