"""API de importação de planilhas."""
from datetime import datetime

from flask import Blueprint, Response, current_app, jsonify, request

from database import get_db
from routes import dados_json, erro, usuario_atual
from services import importacao as svc
from services.validacao import ErroValidacao

bp = Blueprint("api_importacao", __name__, url_prefix="/api/importacao")


def _pasta():
    return current_app.config["UPLOAD_DIR"]


@bp.post("/previa")
def previa():
    arquivo = request.files.get("arquivo")
    if arquivo is None or not arquivo.filename:
        return erro("Selecione uma planilha (.xlsx ou .csv).")
    try:
        r = svc.gerar_previa(get_db(), _pasta(), arquivo.filename, arquivo.read())
    except ErroValidacao as e:
        return erro(e.mensagem)
    return jsonify({"ok": True, **r})


@bp.post("/confirmar")
def confirmar():
    d = dados_json()
    try:
        r = svc.confirmar(get_db(), _pasta(), d.get("token"), d.get("atualizar_linhas") or [],
                          usuario=usuario_atual())
    except ErroValidacao as e:
        return erro(e.mensagem)
    except Exception:
        current_app.logger.exception("Falha na importação")
        return erro("A importação falhou e NADA foi gravado. Os dados continuam como estavam.", 500)
    return jsonify({"ok": True, **r})


@bp.post("/cancelar")
def cancelar():
    try:
        svc.cancelar(_pasta(), dados_json().get("token"))
    except ErroValidacao as e:
        return erro(e.mensagem)
    return jsonify({"ok": True, "mensagem": "Importação cancelada. Nada foi gravado."})


@bp.get("/historico")
def historico():
    return jsonify({"ok": True, "itens": svc.listar_importacoes(get_db())})


def _csv(conteudo, nome):
    return Response(conteudo, mimetype="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{nome}"'})


@bp.get("/previa/<token>/erros.csv")
def erros_previa(token):
    try:
        p = svc.carregar_previa(_pasta(), token)
    except ErroValidacao as e:
        return erro(e.mensagem, 404)
    return _csv(svc.relatorio_erros_csv(svc.erros_da_previa(p["registros"])), "erros_previa_importacao.csv")


@bp.get("/<int:importacao_id>/erros.csv")
def erros_importacao(importacao_id):
    try:
        erros = svc.erros_da_importacao(get_db(), importacao_id)
    except ErroValidacao as e:
        return erro(e.mensagem, 404)
    return _csv(svc.relatorio_erros_csv(erros), f"erros_importacao_{importacao_id}.csv")


@bp.get("/modelo.xlsx")
def modelo_xlsx():
    return Response(svc.modelo_xlsx(),
                    mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": 'attachment; filename="modelo_importacao_produtos.xlsx"'})


@bp.get("/modelo.csv")
def modelo_csv():
    return _csv(svc.modelo_csv(), "modelo_importacao_produtos.csv")
