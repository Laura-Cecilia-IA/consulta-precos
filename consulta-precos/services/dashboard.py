"""Indicadores da página inicial — todos calculados a partir do banco."""
from datetime import datetime

from services.historico import CAMPOS


def resumo(conn):
    hoje = datetime.now().strftime("%Y-%m-%d")
    um = lambda sql, *p: conn.execute(sql, p).fetchone()[0]  # noqa: E731
    produtos_recentes = conn.execute(
        """SELECT p.id, p.nome, p.codigo_barras, p.preco_centavos, p.criado_em, c.nome AS categoria
           FROM produtos p LEFT JOIN categorias c ON c.id = p.categoria_id
           ORDER BY p.criado_em DESC, p.id DESC LIMIT 5"""
    ).fetchall()
    ultimas_alteracoes = conn.execute(
        f"SELECT {CAMPOS} FROM historico_precos h WHERE h.preco_anterior_centavos IS NOT NULL "
        "ORDER BY h.criado_em DESC, h.id DESC LIMIT 5"
    ).fetchall()
    # Códigos procurados que não existiam — e que continuam sem cadastro.
    nao_encontrados = conn.execute(
        """SELECT c.termo AS codigo, COUNT(*) AS vezes, MAX(c.criado_em) AS ultima_vez
           FROM consultas c
           WHERE c.por_codigo = 1 AND c.encontrado = 0
             AND NOT EXISTS (SELECT 1 FROM produtos p WHERE p.codigo_barras = c.termo)
           GROUP BY c.termo ORDER BY ultima_vez DESC LIMIT 5"""
    ).fetchall()
    return {
        "total_produtos": um("SELECT COUNT(*) FROM produtos"),
        "total_categorias": um("SELECT COUNT(*) FROM categorias"),
        "total_consultas": um("SELECT COUNT(*) FROM consultas"),
        "consultas_hoje": um("SELECT COUNT(*) FROM consultas WHERE criado_em >= ?", f"{hoje} 00:00:00"),
        "total_alteracoes": um("SELECT COUNT(*) FROM historico_precos WHERE preco_anterior_centavos IS NOT NULL"),
        "produtos_recentes": [dict(r) for r in produtos_recentes],
        "ultimas_alteracoes": [dict(r) for r in ultimas_alteracoes],
        "nao_encontrados": [dict(r) for r in nao_encontrados],
    }
