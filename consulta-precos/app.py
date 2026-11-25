"""Ponto de entrada da aplicação "Consulta de Preços".

Uso:
    python app.py                 -> http://localhost:5000 (somente este computador)
    python app.py --rede          -> acessível por outros aparelhos da rede (HTTP)
    python app.py --rede --https  -> HTTPS com certificado local (necessário para a
                                     câmera do celular funcionar pela rede)
"""
import argparse
import logging
import os
import secrets
import socket
import threading
import time

from flask import Flask, jsonify, render_template, request
from werkzeug.exceptions import HTTPException, RequestEntityTooLarge

import database
from config import Config
from services.backup import Agendador, executar_se_necessario
from services.validacao import formatar_reais


def create_app(overrides=None):
    app = Flask(__name__)
    app.config.from_object(Config)
    if overrides:
        app.config.update(overrides)

    for pasta in (app.config["DATA_DIR"], os.path.dirname(app.config["DATABASE"]),
                  app.config["BACKUP_DIR"], app.config["UPLOAD_DIR"]):
        os.makedirs(pasta, exist_ok=True)
    database.init_db(app.config["DATABASE"])
    app.teardown_appcontext(database.close_db)
    app.secret_key = _chave_secreta(app.config["DATA_DIR"])

    if app.config.get("ATRAS_DE_PROXY"):  # hospedagem (PythonAnywhere etc.): HTTPS termina no proxy
        from werkzeug.middleware.proxy_fix import ProxyFix
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    from routes import api_backup, api_historico, api_importacao, api_produtos, auth, paginas
    auth.configurar_sessao(app)
    for mod in (auth, paginas, api_produtos, api_historico, api_importacao, api_backup):
        app.register_blueprint(mod.bp)
    app.before_request(auth.proteger)

    @app.context_processor
    def usuario_template():
        from flask import g
        return {"usuario": getattr(g, "usuario", None)}

    # Backup automático "oportunista": a cada requisição (no máximo 1x por minuto)
    # verifica se chegou a hora. Funciona também em hospedagens sem threads.
    if app.config.get("BACKUP_SCHEDULER"):
        verificador = {"ultimo": 0.0, "lock": threading.Lock()}

        @app.after_request
        def backup_oportunista(resp):
            agora_s = time.time()
            if agora_s - verificador["ultimo"] >= app.config["BACKUP_CHECK_INTERVAL_SECONDS"] \
                    and verificador["lock"].acquire(blocking=False):
                try:
                    verificador["ultimo"] = agora_s
                    b = executar_se_necessario(app.config["DATABASE"], app.config["BACKUP_DIR"])
                    if b:
                        app.logger.info("Backup automático criado: %s", b["arquivo"])
                except Exception as exc:  # nunca afeta a resposta ao usuário
                    app.logger.error("Falha no backup automático: %s", exc)
                finally:
                    verificador["lock"].release()
            return resp

    app.jinja_env.filters["reais"] = formatar_reais

    @app.errorhandler(RequestEntityTooLarge)
    def muito_grande(_e):
        return jsonify({"ok": False, "erro": "Arquivo muito grande (limite de 50 MB)."}), 413

    @app.errorhandler(Exception)
    def erro_geral(e):
        if isinstance(e, HTTPException):
            if request.path.startswith("/api/"):
                return jsonify({"ok": False, "erro": e.description}), e.code
            if e.code == 404:
                return render_template("404.html", pagina=None), 404
            return e
        app.logger.exception("Erro inesperado")
        if request.path.startswith("/api/"):
            return jsonify({"ok": False, "erro": "Erro interno ao acessar o banco de dados. "
                                                 "Nenhuma informação foi perdida; tente novamente."}), 500
        return render_template("404.html", pagina=None, erro_interno=True), 500

    @app.after_request
    def cabecalhos(resp):
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        if request.path.startswith("/api/"):
            resp.headers["Cache-Control"] = "no-store"
        return resp

    return app


def _chave_secreta(data_dir):
    """Chave que assina o cookie de login. Gerada uma vez e guardada na pasta de dados."""
    if os.environ.get("PRECOS_SECRET_KEY"):
        return os.environ["PRECOS_SECRET_KEY"]
    caminho = os.path.join(data_dir, "chave_secreta.txt")
    if os.path.exists(caminho):
        with open(caminho, encoding="utf-8") as f:
            chave = f.read().strip()
        if len(chave) >= 32:
            return chave
    chave = secrets.token_hex(32)
    with open(caminho, "w", encoding="utf-8") as f:
        f.write(chave)
    return chave


def _avisar_configuracao(app):
    """Na primeira execução, mostra no console o código para criar o administrador."""
    from services import usuarios
    conn = database.connect(app.config["DATABASE"])
    try:
        if not usuarios.existe_algum(conn):
            codigo = usuarios.codigo_configuracao(app.config["DATA_DIR"])
            print("  PRIMEIRO ACESSO: abra o sistema e use o código de configuração:  " + codigo + "\n")
    finally:
        conn.close()


def _ip_local():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        return "127.0.0.1"


def main():
    parser = argparse.ArgumentParser(description="Sistema de Consulta e Gerenciamento de Preços")
    parser.add_argument("--porta", type=int, default=int(os.environ.get("PORTA", 5000)))
    parser.add_argument("--rede", action="store_true", help="permite acesso por outros aparelhos da rede local")
    parser.add_argument("--https", action="store_true", help="usa HTTPS com certificado autoassinado")
    parser.add_argument("--dados", help="pasta alternativa para banco, backups e uploads (ex.: testes)")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    overrides = None
    if args.dados:
        base = os.path.abspath(args.dados)
        overrides = {"DATA_DIR": base, "DATABASE": os.path.join(base, "precos.db"),
                     "BACKUP_DIR": os.path.join(base, "backups"), "UPLOAD_DIR": os.path.join(base, "uploads")}
    overrides = overrides or {}
    if args.https:
        overrides["SESSION_COOKIE_SECURE"] = True
    app = create_app(overrides)
    # Computador local: além da verificação por requisição, uma thread garante o
    # backup automático mesmo quando ninguém está usando o sistema.
    if app.config.get("BACKUP_SCHEDULER"):
        Agendador(app.config["DATABASE"], app.config["BACKUP_DIR"],
                  app.config["BACKUP_CHECK_INTERVAL_SECONDS"], app.logger).start()
    host = "0.0.0.0" if args.rede else "127.0.0.1"
    esquema = "https" if args.https else "http"

    print("\n  Consulta de Preços está rodando.")
    print(f"  Neste computador:  {esquema}://localhost:{args.porta}")
    if args.rede:
        print(f"  Na rede (celular): {esquema}://{_ip_local()}:{args.porta}")
    print("  Para encerrar, feche esta janela ou pressione Ctrl+C.\n")
    _avisar_configuracao(app)

    if args.https:
        from werkzeug.serving import make_ssl_devcert, run_simple
        base = os.path.join(app.config["DATA_DIR"], "certificado")
        if not (os.path.exists(base + ".crt") and os.path.exists(base + ".key")):
            make_ssl_devcert(base, host="*")
        run_simple(host, args.porta, app, ssl_context=(base + ".crt", base + ".key"), threaded=True)
    else:
        from waitress import serve
        serve(app, host=host, port=args.porta, threads=8)


if __name__ == "__main__":
    main()
