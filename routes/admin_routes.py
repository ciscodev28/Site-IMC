
from flask import (
    Blueprint,
    render_template,
    request,
    redirect,
    url_for,
    session,
    flash,
    abort
)

from services.auth_service import (
    listar_usuarios,
    buscar_usuario_por_id,
    criar_usuario,
    editar_usuario,
    excluir_usuario,
    reativar_usuario
)

from utils.decorators import admin_required


def criar_blueprint_admin(salvar_foto_perfil):

    admin_bp = Blueprint("admin", __name__)

    # ========================================================
    # PAINEL ADMINISTRATIVO
    # ========================================================

    @admin_bp.route("/admin/painel")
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

    # ========================================================
    # CRIAR USUARIO
    # ========================================================

    @admin_bp.route("/admin/criar-usuario", methods=["POST"])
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

        return redirect(url_for("admin.painel_admin"))

    # ========================================================
    # EDITAR USUARIO
    # ========================================================

    @admin_bp.route(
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

                return redirect(url_for("admin.painel_admin"))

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

    # ========================================================
    # DESATIVAR USUARIO
    # ========================================================

    @admin_bp.route(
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

            return redirect(url_for("admin.painel_admin"))

        try:
            if excluir_usuario(usuario_id):
                flash("Usuario desativado com sucesso.", "success")
            else:
                flash("Usuario nao encontrado ou ja desativado.", "error")

        except ValueError as erro:
            flash(str(erro), "error")

        return redirect(url_for("admin.painel_admin"))

    # ========================================================
    # REATIVAR USUARIO
    # ========================================================

    @admin_bp.route(
        "/admin/reativar-usuario/<int:usuario_id>",
        methods=["POST"]
    )
    @admin_required
    def rota_reativar_usuario(usuario_id):

        if reativar_usuario(usuario_id):
            flash("Usuario reativado com sucesso.", "success")
        else:
            flash("Usuario nao encontrado ou ja esta ativo.", "error")

        return redirect(url_for("admin.painel_admin"))

    return admin_bp
