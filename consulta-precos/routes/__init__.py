"""Rotas HTTP (páginas e API JSON)."""
from flask import g, jsonify, request


def usuario_atual():
    """Nome do usuário logado (gravado no histórico de preços)."""
    u = getattr(g, "usuario", None)
    return u["nome"] if u else None


def erro(mensagem, status=400, **extra):
    return jsonify({"ok": False, "erro": mensagem, **extra}), status


def dados_json():
    return request.get_json(silent=True) or {}
