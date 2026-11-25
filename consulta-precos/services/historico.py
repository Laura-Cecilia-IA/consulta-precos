"""Consultas sobre o histórico de preços e estatísticas para os gráficos."""
from services.validacao import limpar_codigo, variantes_codigo

CAMPOS = """
h.id, h.produto_id, h.nome_produto, h.codigo_barras,
h.preco_anterior_centavos, h.preco_novo_centavos,
(h.preco_novo_centavos - h.preco_anterior_centavos) AS diferenca_centavos,
CASE WHEN h.preco_anterior_centavos > 0
     THEN ROUND((h.preco_novo_centavos - h.preco_anterior_centavos) * 100.0 / h.preco_anterior_centavos, 2)
END AS percentual,
h.origem, h.usuario, h.criado_em
"""


def _filtros(q=None, inicio=None, fim=None, tipo=None, codigo=None, produto_id=None):
    where, params = [], []
    q = (q or "").strip()
    if q:
        cod = limpar_codigo(q)
        if cod.isdigit():
            where.append("(h.codigo_barras LIKE ? OR h.nome_produto LIKE ?)")
            params += [cod + "%", f"%{q}%"]
        else:
            for termo in q.split():
                where.append("h.nome_produto LIKE ?")
                params.append(f"%{termo}%")
    if codigo:
        variantes = variantes_codigo(limpar_codigo(codigo))
        where.append(f"h.codigo_barras IN ({','.join('?' * len(variantes))})")
        params += variantes
    if produto_id:
        where.append("h.produto_id = ?")
        params.append(int(produto_id))
    if inicio:
        where.append("h.criado_em >= ?")
        params.append(f"{inicio} 00:00:00")
    if fim:
        where.append("h.criado_em <= ?")
        params.append(f"{fim} 23:59:59")
    if tipo == "aumento":
        where.append("h.preco_anterior_centavos IS NOT NULL AND h.preco_novo_centavos > h.preco_anterior_centavos")
    elif tipo == "reducao":
        where.append("h.preco_anterior_centavos IS NOT NULL AND h.preco_novo_centavos < h.preco_anterior_centavos")
    elif tipo == "cadastro":
        where.append("h.preco_anterior_centavos IS NULL")
    elif tipo == "alteracoes":
        where.append("h.preco_anterior_centavos IS NOT NULL")
    return (" WHERE " + " AND ".join(where)) if where else "", params


def listar(conn, pagina=1, por_pagina=30, **filtros):
    sql_where, params = _filtros(**filtros)
    por_pagina = max(5, min(int(por_pagina or 30), 200))
    total = conn.execute(f"SELECT COUNT(*) FROM historico_precos h{sql_where}", params).fetchone()[0]
    paginas = max(1, -(-total // por_pagina))
    pagina = max(1, min(int(pagina or 1), paginas))
    rows = conn.execute(
        f"SELECT {CAMPOS} FROM historico_precos h{sql_where} ORDER BY h.criado_em DESC, h.id DESC "
        "LIMIT ? OFFSET ?",
        params + [por_pagina, (pagina - 1) * por_pagina],
    ).fetchall()
    return {"itens": [dict(r) for r in rows], "total": total, "pagina": pagina,
            "paginas": paginas, "por_pagina": por_pagina}


def todos(conn, **filtros):
    sql_where, params = _filtros(**filtros)
    rows = conn.execute(
        f"SELECT {CAMPOS} FROM historico_precos h{sql_where} ORDER BY h.criado_em DESC, h.id DESC",
        params,
    ).fetchall()
    return [dict(r) for r in rows]


def evolucao_produto(conn, codigo):
    """Série temporal de preços de um produto (ordem cronológica)."""
    variantes = variantes_codigo(limpar_codigo(codigo))
    rows = conn.execute(
        f"SELECT {CAMPOS} FROM historico_precos h "
        f"WHERE h.codigo_barras IN ({','.join('?' * len(variantes))}) ORDER BY h.criado_em, h.id",
        variantes,
    ).fetchall()
    return [dict(r) for r in rows]


def estatisticas(conn, inicio=None, fim=None, q=None):
    sql_where, params = _filtros(q=q, inicio=inicio, fim=fim, tipo="alteracoes")
    linha = conn.execute(
        f"""SELECT
              SUM(CASE WHEN h.preco_novo_centavos > h.preco_anterior_centavos THEN 1 ELSE 0 END) AS aumentos,
              SUM(CASE WHEN h.preco_novo_centavos < h.preco_anterior_centavos THEN 1 ELSE 0 END) AS reducoes
            FROM historico_precos h{sql_where}""",
        params,
    ).fetchone()
    maiores = conn.execute(
        f"""SELECT h.codigo_barras, MAX(h.nome_produto) AS nome_produto,
                   COUNT(*) AS alteracoes,
                   MAX(ABS((h.preco_novo_centavos - h.preco_anterior_centavos) * 100.0
                           / h.preco_anterior_centavos)) AS maior_percentual_abs,
                   SUM(h.preco_novo_centavos - h.preco_anterior_centavos) AS variacao_total_centavos
            FROM historico_precos h{sql_where}
            GROUP BY h.codigo_barras
            ORDER BY maior_percentual_abs DESC
            LIMIT 10""",
        params,
    ).fetchall()
    return {
        "aumentos": linha["aumentos"] or 0,
        "reducoes": linha["reducoes"] or 0,
        "maiores_alteracoes": [dict(r) for r in maiores],
    }
