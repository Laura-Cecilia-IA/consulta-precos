"""Páginas HTML (o conteúdo é carregado via API pelo JavaScript)."""
from flask import Blueprint, abort, g, redirect, render_template, url_for

from database import get_db
from services import produtos as svc

bp = Blueprint("paginas", __name__)


@bp.get("/")
def inicio():
    # Funcionário não tem página inicial: vai direto para a consulta
    if g.usuario and g.usuario["papel"] != "admin":
        return redirect(url_for("paginas.consultar"))
    return render_template("inicio.html", pagina="inicio")


@bp.get("/consultar")
def consultar():
    return render_template("consultar.html", pagina="consultar")


@bp.get("/cadastrar")
def cadastrar():
    return render_template("cadastrar.html", pagina="cadastrar")


@bp.get("/produtos")
def produtos():
    return render_template("produtos.html", pagina="produtos")


@bp.get("/alterar-preco")
def alterar_preco():
    return render_template("editar.html", pagina="alterar", produto_id=None)


@bp.get("/produtos/<int:produto_id>/editar")
def editar(produto_id):
    try:
        svc.buscar_por_id(get_db(), produto_id)
    except svc.NaoEncontrado:
        abort(404)
    return render_template("editar.html", pagina="produtos", produto_id=produto_id)


@bp.get("/historico")
def historico():
    return render_template("historico.html", pagina="historico")


@bp.get("/importar")
def importar():
    return render_template("importar.html", pagina="importar")


@bp.get("/backup")
def backup():
    return render_template("backup.html", pagina="backup")
