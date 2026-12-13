
import os
import math
import uuid

from flask import (
    render_template,
    request,
    redirect,
    url_for,
    session,
    flash
)

from services.auth_service import (
    buscar_usuario_por_id,
    editar_usuario,
    excluir_usuario
)

from services.tracking_service import (
    obter_dados_imc_mais_recente,
    listar_historico,
    registrar_medida
)

from services.saude_service import (
    calcular_imc,
    calcular_gordura_corporal
)

from services.metas_service import (
    listar_metas,
    criar_meta,
    editar_meta,
    alterar_status_meta,
    excluir_meta
)

from utils.decorators import login_required


def registrar_rotas(app, FOTO_PADRAO, salvar_foto_perfil,
                    salvar_foto_evolucao):

    # ========================================================
    # PERFIL DO USUARIO
    # ========================================================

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

    # ========================================================
    # EDICAO DO PROPRIO PERFIL
    # ========================================================

    @app.route("/editar-perfil", methods=["GET", "POST"])
    @login_required
    def editar_perfil():

        usuario_id = session["user_id"]
        usuario = buscar_usuario_por_id(usuario_id)

        if usuario is None or usuario.get("excluido", False):
            session.clear()
            abort(401)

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

    # ========================================================
    # EXCLUSAO DA PROPRIA CONTA
    # ========================================================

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

    # ========================================================
    # DASHBOARD DO USUARIO
    # ========================================================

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
            "periodicidades": [
                item.get("periodicidade")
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

    # ========================================================
    # REGISTRO DE MEDIDAS
    # ========================================================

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
                    "..",
                    caminho_foto
                )

                caminho_completo = os.path.abspath(caminho_completo)

                if os.path.exists(caminho_completo):
                    os.remove(caminho_completo)

                raise

            flash("Medição registrada com sucesso!", "success")

        except ValueError as erro:

            flash(str(erro), "error")

        return redirect(url_for("dashboard"))

    # ========================================================
    # ROTAS DE METAS
    # ========================================================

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
