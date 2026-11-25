"""Login, primeira configuração, usuários e proteção de todas as rotas."""
import os
from datetime import timedelta

from flask import (Blueprint, current_app, g, jsonify, redirect, render_template, request,
                   session, url_for)

from database import get_db
from routes import dados_json, erro
from services import usuarios as svc
from services.validacao import ErroValidacao

bp = Blueprint("auth", __name__)

# Rotas liberadas sem login
PUBLICAS = {"auth.entrar", "auth.api_entrar", "auth.configurar", "auth.api_configurar", "static"}

# Funcionário: SOMENTE consulta de preços (lista do que é permitido; todo o resto
# — cadastro, edição, preços, histórico, lista, importação, backup, usuários — é do administrador).
FUNCIONARIO_PERMITIDO = {
    "paginas.inicio", "paginas.consultar",
    "api_produtos.consulta", "api_produtos.detalhe",
    "auth.sair", "auth.api_eu", "auth.api_trocar_senha", "auth.trocar_senha_pagina",
}

METODOS_SEGUROS = {"GET", "HEAD", "OPTIONS"}
TROCA_LIBERADA = {"auth.trocar_senha_pagina", "auth.api_trocar_senha", "auth.sair", "auth.api_eu"}


def _ip():
    return request.headers.get("X-Real-IP") or request.remote_addr or "?"


def _e_api():
    return request.path.startswith("/api/")


def proteger():
    """Executado antes de toda requisição (registrado em app.py)."""
    g.usuario = None
    if request.endpoint in PUBLICAS:
        return None

    # Proteção CSRF: requisições que alteram dados precisam vir do nosso JavaScript
    # (um site de terceiros não consegue enviar este cabeçalho).
    if request.method not in METODOS_SEGUROS and request.headers.get("X-Requested-With") != "fetch":
        return erro("Requisição recusada.", 403)

    conn = get_db()
    if not svc.existe_algum(conn):
        session.clear()
        if _e_api():
            return erro("Sistema ainda não configurado.", 401, configurar=True)
        return redirect(url_for("auth.configurar"))

    uid = session.get("uid")
    usuario = svc.buscar(conn, uid) if uid else None
    if usuario is None or not usuario["ativo"]:
        session.clear()
        if _e_api():
            return erro("Sua sessão expirou. Entre novamente.", 401, login=True)
        proximo = request.full_path.rstrip("?") if request.path != "/" else None
        return redirect(url_for("auth.entrar", proximo=proximo))
    g.usuario = usuario

    # Senha provisória: só libera o sistema depois de definir a senha definitiva
    if usuario["trocar_senha"] and request.endpoint not in TROCA_LIBERADA:
        if _e_api():
            return erro("Defina sua nova senha para continuar.", 403, trocar_senha=True)
        return redirect(url_for("auth.trocar_senha_pagina"))

    if usuario["papel"] != "admin" and request.endpoint not in FUNCIONARIO_PERMITIDO:
        if _e_api():
            return erro("Funcionários só podem consultar preços.", 403)
        if request.endpoint is None:  # página inexistente
            return None
        return render_template("404.html", pagina=None, sem_permissao=True), 403
    return None


def _proximo_seguro(valor):
    # evita redirecionamento para outros sites
    if valor and valor.startswith("/") and not valor.startswith("//") and "\\" not in valor:
        return valor
    return url_for("paginas.inicio")


# --------------------------------------------------------------- páginas
@bp.get("/entrar")
def entrar():
    if not svc.existe_algum(get_db()):
        return redirect(url_for("auth.configurar"))
    return render_template("entrar.html", proximo=_proximo_seguro(request.args.get("proximo")))


@bp.get("/configurar")
def configurar():
    if svc.existe_algum(get_db()):
        return redirect(url_for("auth.entrar"))
    svc.codigo_configuracao(current_app.config["DATA_DIR"])  # garante que o arquivo existe
    return render_template("configurar.html")


@bp.get("/sair")
def sair():
    session.clear()
    return redirect(url_for("auth.entrar"))


@bp.get("/trocar-senha")
def trocar_senha_pagina():
    if not g.usuario["trocar_senha"]:
        return redirect(url_for("paginas.inicio"))
    return render_template("trocar_senha.html")


@bp.get("/usuarios")
def usuarios_pagina():
    return render_template("usuarios.html", pagina="usuarios")


# --------------------------------------------------------------- API
def _iniciar_sessao(usuario, lembrar):
    session.clear()
    session["uid"] = usuario["id"]
    session.permanent = bool(lembrar)


@bp.post("/api/auth/entrar")
def api_entrar():
    d = dados_json()
    nome, senha, ip = (d.get("nome") or "").strip(), d.get("senha") or "", _ip()
    if svc.bloqueado(nome, ip):
        return erro("Muitas tentativas erradas. Aguarde 5 minutos e tente novamente.", 429)
    conn = get_db()
    usuario = svc.autenticar(conn, nome, senha)
    if usuario is None:
        svc.registrar_falha(nome, ip)
        return erro("Usuário ou senha incorretos.", 401)
    svc.limpar_falhas(nome, ip)
    _iniciar_sessao(usuario, d.get("lembrar"))
    proximo = url_for("auth.trocar_senha_pagina") if usuario["trocar_senha"] else _proximo_seguro(d.get("proximo"))
    return jsonify({"ok": True, "usuario": usuario, "proximo": proximo})


@bp.post("/api/auth/configurar")
def api_configurar():
    conn = get_db()
    if svc.existe_algum(conn):
        return erro("O sistema já foi configurado.", 400)
    d = dados_json()
    pasta = current_app.config["DATA_DIR"]
    codigo = (d.get("codigo") or "").strip().upper()
    if svc.bloqueado("__configurar__", _ip()):
        return erro("Muitas tentativas erradas. Aguarde 5 minutos.", 429)
    if codigo != svc.codigo_configuracao(pasta):
        svc.registrar_falha("__configurar__", _ip())
        return erro("Código de configuração incorreto.", 400, campos={"codigo": "Código incorreto."})
    if d.get("senha") != d.get("senha_confirmacao"):
        return erro("As senhas não conferem.", 400, campos={"senha_confirmacao": "As senhas não conferem."})
    try:
        usuario = svc.criar(conn, d.get("nome"), d.get("senha"), "admin")
    except ErroValidacao as e:
        return erro(e.mensagem, 400, campos={e.campo: e.mensagem} if e.campo else {})
    svc.apagar_codigo(pasta)
    _iniciar_sessao(usuario, True)
    return jsonify({"ok": True, "usuario": usuario})


@bp.post("/api/auth/senha")
def api_trocar_senha():
    d = dados_json()
    if d.get("senha_nova") != d.get("senha_confirmacao"):
        return erro("As senhas novas não conferem.")
    try:
        svc.trocar_propria_senha(get_db(), g.usuario["id"], d.get("senha_atual"), d.get("senha_nova"))
    except ErroValidacao as e:
        return erro(e.mensagem)
    if g.usuario["papel"] == "admin":  # a senha provisória deixa de existir
        try:
            os.remove(svc.arquivo_senha_inicial(current_app.config["DATA_DIR"]))
        except OSError:
            pass
    return jsonify({"ok": True, "mensagem": "Senha alterada com sucesso."})


@bp.get("/api/auth/eu")
def api_eu():
    return jsonify({"ok": True, "usuario": g.usuario})


@bp.get("/api/usuarios")
def api_listar():
    return jsonify({"ok": True, "itens": svc.listar(get_db()), "papeis": svc.PAPEIS})


@bp.post("/api/usuarios")
def api_criar():
    d = dados_json()
    try:
        u = svc.criar(get_db(), d.get("nome"), d.get("senha"), d.get("papel") or "funcionario", trocar_senha=True)
    except ErroValidacao as e:
        return erro(e.mensagem, 400, campos={e.campo: e.mensagem} if e.campo else {})
    return jsonify({"ok": True, "usuario": u, "mensagem": f"Usuário {u['nome']} criado."}), 201


@bp.put("/api/usuarios/<int:usuario_id>")
def api_atualizar(usuario_id):
    d = dados_json()
    try:
        u = svc.atualizar(get_db(), usuario_id, papel=d.get("papel"), ativo=d.get("ativo"),
                          senha=d.get("senha") or None)
    except ErroValidacao as e:
        return erro(e.mensagem)
    return jsonify({"ok": True, "usuario": u, "mensagem": "Usuário atualizado."})


def configurar_sessao(app):
    app.config.setdefault("PERMANENT_SESSION_LIFETIME", timedelta(days=30))
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    app.config["SESSION_COOKIE_NAME"] = "precos_sessao"
