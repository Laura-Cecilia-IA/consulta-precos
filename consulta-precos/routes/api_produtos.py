"""API de produtos, consulta, categorias e dashboard."""
from flask import Blueprint, jsonify, request

from database import get_db
from routes import dados_json, erro, usuario_atual
from services import dashboard
from services import produtos as svc
from services.validacao import ErroValidacao

bp = Blueprint("api_produtos", __name__, url_prefix="/api")


def _erro_validacao(e: ErroValidacao, status=400):
    extra = {"campos": getattr(e, "erros", None) or ({e.campo: e.mensagem} if e.campo else {})}
    if getattr(e, "produto_id", None):
        extra["produto_id"] = e.produto_id
    return erro(e.mensagem, status, **extra)


@bp.get("/consulta")
def consulta():
    try:
        return jsonify({"ok": True, **svc.consultar(get_db(), request.args.get("termo"))})
    except ErroValidacao as e:
        return _erro_validacao(e)


@bp.get("/produtos")
def listar():
    a = request.args
    try:
        r = svc.listar(get_db(), q=a.get("q"), categoria_id=a.get("categoria"),
                       ordem=a.get("ordem", "nome"), direcao=a.get("direcao", "asc"),
                       pagina=a.get("pagina", 1, type=int), por_pagina=a.get("por_pagina", 25, type=int))
    except ValueError:
        return erro("Filtro inválido.")
    return jsonify({"ok": True, **r})


@bp.get("/produtos/codigo/<codigo>")
def por_codigo(codigo):
    p = svc.buscar_por_codigo(get_db(), codigo)
    if p is None:
        return erro("Produto não encontrado.", 404)
    return jsonify({"ok": True, "produto": p})


@bp.get("/produtos/<int:produto_id>")
def detalhe(produto_id):
    try:
        return jsonify({"ok": True, "produto": svc.buscar_por_id(get_db(), produto_id)})
    except svc.NaoEncontrado as e:
        return erro(str(e), 404)


@bp.post("/produtos")
def criar():
    try:
        p = svc.criar_produto(get_db(), dados_json(), usuario=usuario_atual())
    except ErroValidacao as e:
        return _erro_validacao(e, 409 if e.campo == "codigo_barras" and "Já existe" in e.mensagem else 400)
    return jsonify({"ok": True, "produto": p, "mensagem": "Produto cadastrado com sucesso."}), 201


@bp.put("/produtos/<int:produto_id>")
def atualizar(produto_id):
    dados = dados_json()
    try:
        p = svc.atualizar_produto(get_db(), produto_id, dados, usuario=usuario_atual())
    except svc.NaoEncontrado as e:
        return erro(str(e), 404)
    except ErroValidacao as e:
        return _erro_validacao(e)
    return jsonify({"ok": True, "produto": p, "mensagem": "Produto atualizado com sucesso."})


@bp.post("/produtos/<int:produto_id>/preco")
def alterar_preco(produto_id):
    d = dados_json()
    if not d.get("confirmado"):
        return erro("Confirme a alteração de preço.")
    try:
        p = svc.alterar_preco(get_db(), produto_id, d.get("preco"), usuario=usuario_atual(),
                              preco_esperado_centavos=d.get("preco_atual_centavos"))
    except svc.NaoEncontrado as e:
        return erro(str(e), 404)
    except ErroValidacao as e:
        return _erro_validacao(e, 409 if "outra pessoa" in e.mensagem else 400)
    return jsonify({"ok": True, "produto": p, "mensagem": "Preço atualizado com sucesso."})


@bp.delete("/produtos/<int:produto_id>")
def excluir(produto_id):
    d = dados_json()
    try:
        produto = svc.buscar_por_id(get_db(), produto_id)
    except svc.NaoEncontrado as e:
        return erro(str(e), 404)
    # Proteção contra exclusão acidental: o cliente precisa reenviar o código.
    if d.get("confirmar_codigo") != produto["codigo_barras"]:
        return erro("Confirmação de exclusão inválida.")
    svc.excluir_produto(get_db(), produto_id)
    return jsonify({"ok": True, "mensagem": f"Produto '{produto['nome']}' excluído. O histórico de preços foi mantido."})


@bp.get("/categorias")
def categorias():
    return jsonify({"ok": True, "itens": svc.listar_categorias(get_db())})


@bp.get("/marcas")
def marcas():
    return jsonify({"ok": True, "itens": svc.listar_marcas(get_db())})


@bp.get("/dashboard")
def painel():
    return jsonify({"ok": True, **dashboard.resumo(get_db())})
