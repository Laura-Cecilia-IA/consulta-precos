"""API do histórico de preços."""
import csv
import io
from datetime import datetime

from flask import Blueprint, Response, jsonify, request

from database import get_db
from routes import erro
from services import historico as svc
from services.validacao import formatar_reais

bp = Blueprint("api_historico", __name__, url_prefix="/api/historico")


def _data(valor):
    if not valor:
        return None
    try:
        return datetime.strptime(valor, "%Y-%m-%d").strftime("%Y-%m-%d")
    except ValueError:
        raise ValueError("Data inválida")


def _filtros():
    a = request.args
    return {"q": a.get("q"), "inicio": _data(a.get("inicio")), "fim": _data(a.get("fim")),
            "tipo": a.get("tipo") or None, "codigo": a.get("codigo") or None}


@bp.get("")
def listar():
    try:
        f = _filtros()
    except ValueError:
        return erro("Data inválida no filtro.")
    r = svc.listar(get_db(), pagina=request.args.get("pagina", 1, type=int),
                   por_pagina=request.args.get("por_pagina", 30, type=int), **f)
    return jsonify({"ok": True, **r})


@bp.get("/estatisticas")
def estatisticas():
    try:
        f = _filtros()
    except ValueError:
        return erro("Data inválida no filtro.")
    return jsonify({"ok": True, **svc.estatisticas(get_db(), inicio=f["inicio"], fim=f["fim"], q=f["q"])})


@bp.get("/produto/<codigo>")
def produto(codigo):
    return jsonify({"ok": True, "itens": svc.evolucao_produto(get_db(), codigo)})


@bp.get("/exportar.csv")
def exportar():
    try:
        f = _filtros()
    except ValueError:
        return erro("Data inválida no filtro.")
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(["Data e hora", "Produto", "Código de barras", "Preço anterior", "Novo preço",
                "Diferença", "Variação (%)", "Origem", "Usuário"])
    origem = {"cadastro": "Cadastro", "alteracao": "Alteração", "importacao": "Importação"}
    for h in svc.todos(get_db(), **f):
        w.writerow([
            h["criado_em"], h["nome_produto"], h["codigo_barras"],
            formatar_reais(h["preco_anterior_centavos"]), formatar_reais(h["preco_novo_centavos"]),
            formatar_reais(h["diferenca_centavos"]),
            "" if h["percentual"] is None else f"{h['percentual']:.2f}".replace(".", ","),
            origem.get(h["origem"], h["origem"]), h["usuario"] or "",
        ])
    nome = datetime.now().strftime("historico_precos_%Y%m%d_%H%M.csv")
    return Response(("﻿" + buf.getvalue()).encode("utf-8"), mimetype="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{nome}"'})
