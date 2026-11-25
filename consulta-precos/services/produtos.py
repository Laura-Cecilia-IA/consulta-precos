"""Regras de negócio de produtos: cadastro, edição, preço, consulta e listagem."""
import sqlite3

from database import agora, transaction
from services.validacao import (
    ErroValidacao,
    texto_opcional,
    validar_codigo_barras,
    validar_nome,
    converter_preco,
    variantes_codigo,
    limpar_codigo,
)

SELECT_PRODUTO = """
SELECT p.id, p.nome, p.codigo_barras, p.preco_centavos, p.descricao,
       p.criado_em, p.atualizado_em,
       p.categoria_id, c.nome AS categoria,
       p.marca_id, m.nome AS marca
FROM produtos p
LEFT JOIN categorias c ON c.id = p.categoria_id
LEFT JOIN marcas m ON m.id = p.marca_id
"""

ORDENACOES = {
    "nome": "p.nome COLLATE NOCASE",
    "preco": "p.preco_centavos",
    "atualizado": "p.atualizado_em",
    "codigo": "p.codigo_barras",
    "categoria": "c.nome COLLATE NOCASE",
}


class NaoEncontrado(LookupError):
    pass


def produto_dict(row):
    if row is None:
        return None
    return {k: row[k] for k in row.keys()}


def _obter_ou_criar(conn, tabela, nome):
    nome = texto_opcional(nome, 80)
    if not nome:
        return None
    row = conn.execute(f"SELECT id FROM {tabela} WHERE nome = ? COLLATE NOCASE", (nome,)).fetchone()
    if row:
        return row["id"]
    cur = conn.execute(f"INSERT INTO {tabela} (nome, criado_em) VALUES (?, ?)", (nome, agora()))
    return cur.lastrowid


def obter_categoria_id(conn, nome):
    return _obter_ou_criar(conn, "categorias", nome)


def obter_marca_id(conn, nome):
    return _obter_ou_criar(conn, "marcas", nome)


def registrar_historico(conn, produto_id, nome, codigo, anterior, novo, origem, usuario):
    conn.execute(
        """INSERT INTO historico_precos
           (produto_id, nome_produto, codigo_barras, preco_anterior_centavos,
            preco_novo_centavos, origem, usuario, criado_em)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (produto_id, nome, codigo, anterior, novo, origem, texto_opcional(usuario, 60), agora()),
    )


def buscar_por_id(conn, produto_id):
    row = conn.execute(SELECT_PRODUTO + " WHERE p.id = ?", (produto_id,)).fetchone()
    if row is None:
        raise NaoEncontrado("Produto não encontrado.")
    return produto_dict(row)


def buscar_por_codigo(conn, codigo):
    codigo = limpar_codigo(codigo)
    if not codigo:
        return None
    variantes = variantes_codigo(codigo)
    marcadores = ",".join("?" * len(variantes))
    row = conn.execute(
        SELECT_PRODUTO + f" WHERE p.codigo_barras IN ({marcadores}) LIMIT 1", variantes
    ).fetchone()
    return produto_dict(row)


def _codigo_existente(conn, codigo, ignorar_id=None):
    variantes = variantes_codigo(codigo)
    marcadores = ",".join("?" * len(variantes))
    params = list(variantes)
    sql = f"SELECT id, nome FROM produtos WHERE codigo_barras IN ({marcadores})"
    if ignorar_id is not None:
        sql += " AND id <> ?"
        params.append(ignorar_id)
    return conn.execute(sql, params).fetchone()


def validar_dados(dados, exigir_preco=True):
    """Valida o payload de produto e devolve um dicionário limpo."""
    erros = {}
    limpo = {}
    for campo, func in (("nome", validar_nome), ("codigo_barras", validar_codigo_barras)):
        try:
            limpo[campo] = func(dados.get(campo))
        except ErroValidacao as e:
            erros[campo] = e.mensagem
    if exigir_preco or dados.get("preco") not in (None, ""):
        try:
            limpo["preco_centavos"] = converter_preco(dados.get("preco"))
        except ErroValidacao as e:
            erros["preco"] = e.mensagem
    limpo["categoria"] = texto_opcional(dados.get("categoria"), 80)
    limpo["marca"] = texto_opcional(dados.get("marca"), 80)
    limpo["descricao"] = texto_opcional(dados.get("descricao"), 1000)
    if erros:
        exc = ErroValidacao(next(iter(erros.values())))
        exc.erros = erros
        raise exc
    return limpo


def criar_produto(conn, dados, usuario=None, origem="cadastro"):
    d = validar_dados(dados)
    with transaction(conn):
        existente = _codigo_existente(conn, d["codigo_barras"])
        if existente:
            exc = ErroValidacao(
                f"Já existe um produto com este código de barras: {existente['nome']}.",
                "codigo_barras",
            )
            exc.erros = {"codigo_barras": exc.mensagem}
            exc.produto_id = existente["id"]
            raise exc
        momento = agora()
        try:
            cur = conn.execute(
                """INSERT INTO produtos (nome, codigo_barras, preco_centavos, categoria_id,
                       marca_id, descricao, criado_em, atualizado_em)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    d["nome"], d["codigo_barras"], d["preco_centavos"],
                    obter_categoria_id(conn, d["categoria"]), obter_marca_id(conn, d["marca"]),
                    d["descricao"], momento, momento,
                ),
            )
        except sqlite3.IntegrityError:
            raise ErroValidacao("Já existe um produto com este código de barras.", "codigo_barras")
        pid = cur.lastrowid
        registrar_historico(conn, pid, d["nome"], d["codigo_barras"], None,
                            d["preco_centavos"], origem, usuario)
    return buscar_por_id(conn, pid)


def atualizar_produto(conn, produto_id, dados, usuario=None):
    """Edita dados cadastrais e, se informado, o preço (registrando no histórico)."""
    atual = buscar_por_id(conn, produto_id)
    base = {
        "nome": atual["nome"], "codigo_barras": atual["codigo_barras"],
        "categoria": atual["categoria"], "marca": atual["marca"], "descricao": atual["descricao"],
    }
    base.update({k: v for k, v in dados.items() if k in base or k == "preco"})
    d = validar_dados(base, exigir_preco=False)
    with transaction(conn):
        if d["codigo_barras"] != atual["codigo_barras"]:
            existente = _codigo_existente(conn, d["codigo_barras"], ignorar_id=produto_id)
            if existente:
                raise ErroValidacao(
                    f"Já existe outro produto com este código: {existente['nome']}.", "codigo_barras"
                )
        novo_preco = d.get("preco_centavos", atual["preco_centavos"])
        conn.execute(
            """UPDATE produtos SET nome = ?, codigo_barras = ?, preco_centavos = ?,
                   categoria_id = ?, marca_id = ?, descricao = ?, atualizado_em = ?
               WHERE id = ?""",
            (
                d["nome"], d["codigo_barras"], novo_preco,
                obter_categoria_id(conn, d["categoria"]), obter_marca_id(conn, d["marca"]),
                d["descricao"], agora(), produto_id,
            ),
        )
        if novo_preco != atual["preco_centavos"]:
            registrar_historico(conn, produto_id, d["nome"], d["codigo_barras"],
                                atual["preco_centavos"], novo_preco, "alteracao", usuario)
    return buscar_por_id(conn, produto_id)


def alterar_preco(conn, produto_id, preco, usuario=None, preco_esperado_centavos=None):
    """Altera somente o preço. ``preco_esperado_centavos`` evita sobrescrever uma
    alteração feita por outra pessoa entre a consulta e a confirmação."""
    novo = converter_preco(preco)
    with transaction(conn):
        row = conn.execute(
            "SELECT id, nome, codigo_barras, preco_centavos FROM produtos WHERE id = ?",
            (produto_id,),
        ).fetchone()
        if row is None:
            raise NaoEncontrado("Produto não encontrado.")
        if preco_esperado_centavos is not None and int(preco_esperado_centavos) != row["preco_centavos"]:
            raise ErroValidacao(
                "O preço deste produto foi alterado por outra pessoa enquanto você editava. "
                "Confira o preço atual e tente novamente.", "preco"
            )
        if novo == row["preco_centavos"]:
            raise ErroValidacao("O novo preço é igual ao preço atual.", "preco")
        conn.execute(
            "UPDATE produtos SET preco_centavos = ?, atualizado_em = ? WHERE id = ?",
            (novo, agora(), produto_id),
        )
        registrar_historico(conn, produto_id, row["nome"], row["codigo_barras"],
                            row["preco_centavos"], novo, "alteracao", usuario)
    return buscar_por_id(conn, produto_id)


def excluir_produto(conn, produto_id):
    """Exclui o produto. O histórico de preços é preservado (produto_id vira NULL)."""
    with transaction(conn):
        produto = buscar_por_id(conn, produto_id)
        conn.execute("DELETE FROM produtos WHERE id = ?", (produto_id,))
    return produto


def consultar(conn, termo, registrar=True):
    """Consulta rápida usada no balcão.

    - Termo numérico: busca exata por código de barras.
    - Texto: busca por nome (até 20 resultados).
    """
    termo = (termo or "").strip()
    if not termo:
        raise ErroValidacao("Digite um código de barras ou o nome do produto.")
    codigo = limpar_codigo(termo)
    por_codigo = codigo.isdigit()
    resultado = {"termo": termo, "por_codigo": por_codigo}

    if por_codigo:
        produto = buscar_por_codigo(conn, codigo)
        if produto is None:  # talvez o usuário tenha digitado parte de um nome numérico
            resultado.update(tipo="nao_encontrado", codigo=codigo)
        else:
            resultado.update(tipo="produto", produto=produto)
    else:
        palavras = [p for p in termo.split() if p]
        where = " AND ".join(["p.nome LIKE ? ESCAPE '\\'"] * len(palavras))
        params = ["%" + p.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
                  for p in palavras]
        rows = conn.execute(
            SELECT_PRODUTO + f" WHERE {where} ORDER BY p.nome COLLATE NOCASE LIMIT 20", params
        ).fetchall()
        if not rows:
            resultado.update(tipo="nao_encontrado")
        elif len(rows) == 1:
            resultado.update(tipo="produto", produto=produto_dict(rows[0]))
        else:
            resultado.update(tipo="lista", produtos=[produto_dict(r) for r in rows])

    if registrar:
        produto_id = resultado["produto"]["id"] if resultado.get("tipo") == "produto" else None
        conn.execute(
            "INSERT INTO consultas (termo, por_codigo, encontrado, produto_id, criado_em) "
            "VALUES (?, ?, ?, ?, ?)",
            (codigo if por_codigo else termo[:120], int(por_codigo),
             int(resultado["tipo"] != "nao_encontrado"), produto_id, agora()),
        )
    return resultado


def listar(conn, q=None, categoria_id=None, ordem="nome", direcao="asc", pagina=1, por_pagina=25):
    where, params = [], []
    q = (q or "").strip()
    if q:
        codigo = limpar_codigo(q)
        termos = [t for t in q.split() if t]
        cond_nome = " AND ".join(["p.nome LIKE ? ESCAPE '\\'"] * len(termos))
        like = ["%" + t.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%" for t in termos]
        if codigo.isdigit():
            where.append(f"(p.codigo_barras LIKE ? OR ({cond_nome}))")
            params.append(codigo + "%")
        else:
            where.append(f"({cond_nome})")
        params.extend(like)
    if categoria_id not in (None, ""):
        if str(categoria_id) == "sem":
            where.append("p.categoria_id IS NULL")
        else:
            where.append("p.categoria_id = ?")
            params.append(int(categoria_id))
    sql_where = (" WHERE " + " AND ".join(where)) if where else ""
    ordem_sql = ORDENACOES.get(ordem, ORDENACOES["nome"])
    direcao_sql = "DESC" if str(direcao).lower() == "desc" else "ASC"
    por_pagina = max(5, min(int(por_pagina or 25), 200))
    total = conn.execute(
        "SELECT COUNT(*) FROM produtos p LEFT JOIN categorias c ON c.id = p.categoria_id" + sql_where,
        params,
    ).fetchone()[0]
    paginas = max(1, -(-total // por_pagina))
    pagina = max(1, min(int(pagina or 1), paginas))
    rows = conn.execute(
        SELECT_PRODUTO + sql_where + f" ORDER BY {ordem_sql} {direcao_sql}, p.id LIMIT ? OFFSET ?",
        params + [por_pagina, (pagina - 1) * por_pagina],
    ).fetchall()
    return {
        "itens": [produto_dict(r) for r in rows],
        "total": total, "pagina": pagina, "paginas": paginas, "por_pagina": por_pagina,
    }


def listar_categorias(conn):
    rows = conn.execute(
        """SELECT c.id, c.nome, COUNT(p.id) AS produtos
           FROM categorias c LEFT JOIN produtos p ON p.categoria_id = c.id
           GROUP BY c.id ORDER BY c.nome COLLATE NOCASE"""
    ).fetchall()
    return [dict(r) for r in rows]


def listar_marcas(conn):
    rows = conn.execute("SELECT id, nome FROM marcas ORDER BY nome COLLATE NOCASE").fetchall()
    return [dict(r) for r in rows]
