from flask import (
    Blueprint,
    request,
    render_template,
    redirect,
    url_for,
    session,
    flash
)

from services.auth_service import (
    buscar_usuario_por_email,
    criar_usuario,
    verificar_senha
)


def criar_blueprint_auth(salvar_foto_perfil):

    auth_bp = Blueprint("auth", __name__)

    @auth_bp.route("/cadastro", methods=["GET", "POST"])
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
                    email=email,
                    idade=idade,
                    sexo=sexo,
                    altura=altura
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

                return redirect(url_for("auth.login"))

            except ValueError as erro:
                return render_template(
                    "register.html",
                    mensagem_erro=str(erro),
                    nome=nome,
                    email=email,
                    idade=idade,
                    sexo=sexo,
                    altura=altura,
                )

        return render_template("register.html")

    @auth_bp.route("/login", methods=["GET", "POST"])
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

            flash(
                "Login realizado com sucesso!",
                "success"
            )

            return redirect(url_for("public.inicio"))

        return render_template("login.html")

    @auth_bp.route("/logout", methods=["POST"])
    def logout():

        session.clear()

        flash("Voce saiu da sua conta.", "success")

        return redirect(url_for("auth.login"))

    return auth_bp
