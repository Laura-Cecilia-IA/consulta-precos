"""API de backup e restauração."""
from flask import Blueprint, current_app, jsonify, request, send_file

from database import get_db
from routes import dados_json, erro
from services import backup as svc
from services.validacao import ErroValidacao

bp = Blueprint("api_backup", __name__, url_prefix="/api/backup")


def _cfg():
    return current_app.config["DATABASE"], current_app.config["BACKUP_DIR"]


@bp.get("")
def listar():
    db_path, pasta = _cfg()
    conn = get_db()
    proximo = svc.proximo_automatico(conn, pasta)
    return jsonify({
        "ok": True,
        "backups": svc.listar_backups(pasta),
        "configuracao": svc.configuracao(conn),
        "proximo_automatico": proximo.strftime("%Y-%m-%d %H:%M:%S") if proximo else None,
        "pasta": pasta,
    })


@bp.post("")
def criar():
    db_path, pasta = _cfg()
    try:
        b = svc.criar_backup(db_path, pasta, "manual")
    except ErroValidacao as e:
        return erro(e.mensagem, 500)
    return jsonify({"ok": True, "backup": b, "mensagem": "Backup criado e verificado com sucesso."}), 201


@bp.put("/configuracao")
def configurar():
    d = dados_json()
    try:
        cfg = svc.salvar_configuracao(get_db(), bool(d.get("ativo")), d.get("frequencia_horas"),
                                      d.get("manter_copias"))
    except ErroValidacao as e:
        return erro(e.mensagem)
    svc.aplicar_retencao(current_app.config["BACKUP_DIR"], cfg["manter_copias"])
    return jsonify({"ok": True, "configuracao": cfg, "mensagem": "Configuração salva."})


@bp.get("/<nome>/download")
def baixar(nome):
    _, pasta = _cfg()
    try:
        caminho = svc.caminho_seguro(pasta, nome)
    except ErroValidacao as e:
        return erro(e.mensagem, 404)
    return send_file(caminho, as_attachment=True, download_name=nome,
                     mimetype="application/vnd.sqlite3")


@bp.post("/<nome>/verificar")
def verificar(nome):
    _, pasta = _cfg()
    try:
        resumo = svc.verificar_arquivo(svc.caminho_seguro(pasta, nome))
    except ErroValidacao as e:
        return erro(e.mensagem)
    return jsonify({"ok": True, "resumo": resumo, "mensagem": "Arquivo íntegro."})


@bp.post("/<nome>/restaurar")
def restaurar(nome):
    if dados_json().get("confirmar") != "RESTAURAR":
        return erro("Para restaurar, digite RESTAURAR na confirmação.")
    db_path, pasta = _cfg()
    try:
        r = svc.restaurar(db_path, pasta, nome)
    except ErroValidacao as e:
        return erro(e.mensagem)
    return jsonify({"ok": True, **r, "mensagem": "Backup restaurado com sucesso."})


@bp.post("/enviar")
def enviar():
    arquivo = request.files.get("arquivo")
    if arquivo is None or not arquivo.filename:
        return erro("Selecione um arquivo de backup (.db).")
    _, pasta = _cfg()
    try:
        nome = svc.salvar_enviado(pasta, arquivo)
    except ErroValidacao as e:
        return erro(e.mensagem)
    return jsonify({"ok": True, "arquivo": nome,
                    "mensagem": "Arquivo verificado e adicionado à lista de backups. Agora você pode restaurá-lo."})
