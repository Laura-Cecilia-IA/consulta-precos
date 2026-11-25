"""Importação de produtos por planilha (.xlsx / .csv) em duas etapas:

1. ``gerar_previa``: lê o arquivo, valida linha a linha e classifica cada
   registro (novo, atualizar preço, sem alteração, erro). Nada é gravado no
   banco — a prévia fica num arquivo JSON temporário identificado por token.
2. ``confirmar``: dentro de UMA transação, grava os novos produtos e somente
   as atualizações de preço que o usuário marcou. Qualquer falha desfaz tudo.
"""
import csv
import io
import json
import os
import re
import secrets
import time

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill

from database import agora, transaction
from services import produtos as svc
from services.validacao import (
    ErroValidacao,
    converter_preco,
    normalizar_cabecalho,
    texto_opcional,
    validar_codigo_barras,
    validar_nome,
    variantes_codigo,
)

COLUNAS_MODELO = ["Nome do produto", "Código de barras", "Preço", "Categoria", "Marca", "Descrição"]

# Nomes de coluna aceitos (já normalizados: minúsculo e sem acento)
ALIASES = {
    "nome": ["nome do produto", "nome", "produto", "nome produto", "descricao do produto"],
    "codigo_barras": ["codigo de barras", "codigo", "cod barras", "cod. barras", "ean", "gtin",
                      "codigo barras", "cod de barras", "barras"],
    "preco": ["preco", "preco (r$)", "preco r$", "preco de venda", "valor", "preco venda",
              "valor (r$)", "preco unitario"],
    "categoria": ["categoria", "secao", "departamento", "grupo"],
    "marca": ["marca", "fabricante"],
    "descricao": ["descricao", "observacao", "observacoes", "obs", "detalhes"],
}
OBRIGATORIAS = ("nome", "codigo_barras", "preco")
EXTENSOES = (".xlsx", ".csv")


class ErroArquivo(ErroValidacao):
    pass


# --------------------------------------------------------------------------- leitura
def _ler_csv(conteudo: bytes):
    texto = None
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            texto = conteudo.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if texto is None or not texto.strip():
        raise ErroArquivo("O arquivo CSV está vazio ou ilegível.")
    amostra = texto[:5000]
    try:
        dialeto = csv.Sniffer().sniff(amostra, delimiters=";,\t|")
        delim = dialeto.delimiter
    except csv.Error:
        delim = ";" if amostra.count(";") >= amostra.count(",") else ","
    return list(csv.reader(io.StringIO(texto), delimiter=delim))


def _ler_xlsx(conteudo: bytes):
    try:
        wb = load_workbook(io.BytesIO(conteudo), read_only=True, data_only=True)
    except Exception:
        raise ErroArquivo("Não foi possível abrir a planilha Excel. Verifique se o arquivo é um .xlsx válido.")
    try:
        ws = wb.worksheets[0]
        linhas = [list(r) for r in ws.iter_rows(values_only=True)]
    finally:
        wb.close()
    return linhas


def ler_linhas(nome_arquivo: str, conteudo: bytes):
    ext = os.path.splitext(nome_arquivo or "")[1].lower()
    if ext not in EXTENSOES:
        raise ErroArquivo("Formato não suportado. Envie um arquivo Excel (.xlsx) ou CSV (.csv).")
    if not conteudo:
        raise ErroArquivo("O arquivo enviado está vazio.")
    if ext == ".xlsx":
        if not conteudo.startswith(b"PK"):
            raise ErroArquivo("O arquivo não é um Excel .xlsx válido.")
        return _ler_xlsx(conteudo)
    if b"\x00" in conteudo[:2000]:
        raise ErroArquivo("O arquivo não parece ser um CSV de texto.")
    return _ler_csv(conteudo)


def mapear_colunas(cabecalho):
    mapa = {}
    for idx, titulo in enumerate(cabecalho):
        n = normalizar_cabecalho(titulo)
        for campo, nomes in ALIASES.items():
            if campo not in mapa and n in nomes:
                mapa[campo] = idx
                break
    faltando = [c for c in OBRIGATORIAS if c not in mapa]
    return mapa, faltando


def _localizar_cabecalho(linhas):
    """Aceita linhas vazias/títulos antes do cabeçalho (até a 10ª linha)."""
    for i, linha in enumerate(linhas[:10]):
        mapa, faltando = mapear_colunas(linha)
        if not faltando:
            return i, mapa
    return None, None


# --------------------------------------------------------------------------- prévia
def gerar_previa(conn, upload_dir, nome_arquivo, conteudo):
    linhas = ler_linhas(nome_arquivo, conteudo)
    linhas = [l for l in linhas if l is not None]
    if not linhas:
        raise ErroArquivo("A planilha não possui dados.")
    idx_cab, mapa = _localizar_cabecalho(linhas)
    if idx_cab is None:
        raise ErroArquivo(
            "Estrutura da planilha incorreta. As colunas obrigatórias são: "
            "'Nome do produto', 'Código de barras' e 'Preço'. Baixe o modelo para conferir."
        )

    registros, vistos = [], {}
    for n_linha, linha in enumerate(linhas[idx_cab + 1:], start=idx_cab + 2):
        valor = lambda campo: (linha[mapa[campo]] if campo in mapa and mapa[campo] < len(linha) else None)  # noqa: E731
        brutos = {c: valor(c) for c in ALIASES}
        if all(v is None or str(v).strip() == "" for v in brutos.values()):
            continue  # linha totalmente vazia
        reg = {
            "linha": n_linha,
            "nome": texto_opcional(brutos["nome"], 200),
            "codigo_barras": texto_opcional(brutos["codigo_barras"], 40),
            "preco_texto": texto_opcional(brutos["preco"], 40),
            "categoria": texto_opcional(brutos["categoria"], 80),
            "marca": texto_opcional(brutos["marca"], 80),
            "descricao": texto_opcional(brutos["descricao"], 1000),
            "erros": [],
        }
        try:
            reg["nome"] = validar_nome(brutos["nome"])
        except ErroValidacao as e:
            reg["erros"].append(e.mensagem)
        try:
            reg["codigo_barras"] = validar_codigo_barras(brutos["codigo_barras"])
        except ErroValidacao as e:
            reg["erros"].append(e.mensagem)
        try:
            reg["preco_centavos"] = converter_preco(brutos["preco"])
        except ErroValidacao as e:
            reg["erros"].append(e.mensagem)

        if not reg["erros"]:
            cod = reg["codigo_barras"]
            chave = "0" + cod if len(cod) == 12 else cod  # UPC-A e EAN-13 "0..." são o mesmo
            if chave in vistos:
                reg["erros"].append(f"Código de barras repetido na planilha (já aparece na linha {vistos[chave]}).")
                reg["status"] = "duplicado"
            else:
                vistos[chave] = n_linha
        registros.append(reg)

    if not registros:
        raise ErroArquivo("A planilha não possui produtos abaixo do cabeçalho.")

    _classificar(conn, registros)
    token = secrets.token_hex(16)
    os.makedirs(upload_dir, exist_ok=True)
    _limpar_previas_antigas(upload_dir)
    with open(os.path.join(upload_dir, f"previa_{token}.json"), "w", encoding="utf-8") as f:
        json.dump({"arquivo": os.path.basename(nome_arquivo), "registros": registros}, f, ensure_ascii=False)
    return {"token": token, "arquivo": os.path.basename(nome_arquivo), **_resumo(registros), "registros": registros}


def _classificar(conn, registros):
    for reg in registros:
        if reg["erros"]:
            reg.setdefault("status", "erro")
            continue
        existente = svc.buscar_por_codigo(conn, reg["codigo_barras"])
        if existente is None:
            reg["status"] = "novo"
            reg.pop("produto_id", None)
        else:
            reg["produto_id"] = existente["id"]
            reg["nome_atual"] = existente["nome"]
            reg["preco_atual_centavos"] = existente["preco_centavos"]
            reg["status"] = "atualizar" if existente["preco_centavos"] != reg["preco_centavos"] else "igual"


def _resumo(registros):
    cont = {"novo": 0, "atualizar": 0, "igual": 0, "erro": 0, "duplicado": 0}
    for r in registros:
        cont[r["status"]] = cont.get(r["status"], 0) + 1
    return {"total": len(registros), "contagem": cont}


def _caminho_previa(upload_dir, token):
    if not re.fullmatch(r"[0-9a-f]{32}", token or ""):
        raise ErroValidacao("Prévia de importação inválida.")
    return os.path.join(upload_dir, f"previa_{token}.json")


def carregar_previa(upload_dir, token):
    caminho = _caminho_previa(upload_dir, token)
    if not os.path.exists(caminho):
        raise ErroValidacao("A prévia expirou ou já foi utilizada. Envie a planilha novamente.")
    with open(caminho, encoding="utf-8") as f:
        return json.load(f)


def cancelar(upload_dir, token):
    caminho = _caminho_previa(upload_dir, token)
    if os.path.exists(caminho):
        os.remove(caminho)


def _limpar_previas_antigas(upload_dir, horas=6):
    limite = time.time() - horas * 3600
    for nome in os.listdir(upload_dir):
        if nome.startswith("previa_") and nome.endswith(".json"):
            caminho = os.path.join(upload_dir, nome)
            try:
                if os.path.getmtime(caminho) < limite:
                    os.remove(caminho)
            except OSError:
                pass


# --------------------------------------------------------------------------- confirmação
def confirmar(conn, upload_dir, token, linhas_atualizar=None, usuario=None, falhar_na_linha=None):
    """Grava a importação de forma transacional.

    ``linhas_atualizar``: números de linha dos produtos existentes cujo preço o
    usuário autorizou atualizar. Os demais existentes são ignorados.
    ``falhar_na_linha``: usado apenas pelos testes para simular uma falha no meio.
    """
    previa = carregar_previa(upload_dir, token)
    registros = previa["registros"]
    autorizadas = {int(x) for x in (linhas_atualizar or [])}
    inseridos = atualizados = ignorados = 0
    erros_detalhe = []

    with transaction(conn):
        _classificar(conn, registros)  # reavalia: o banco pode ter mudado desde a prévia
        for reg in registros:
            if falhar_na_linha is not None and reg["linha"] == falhar_na_linha:
                raise RuntimeError("Falha simulada durante a importação")
            status = reg["status"]
            if status in ("erro", "duplicado"):
                erros_detalhe.append({"linha": reg["linha"], "nome": reg.get("nome"),
                                      "codigo_barras": reg.get("codigo_barras"),
                                      "preco": reg.get("preco_texto"), "erros": reg["erros"]})
            elif status == "novo":
                momento = agora()
                cur = conn.execute(
                    """INSERT INTO produtos (nome, codigo_barras, preco_centavos, categoria_id,
                           marca_id, descricao, criado_em, atualizado_em)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                    (reg["nome"], reg["codigo_barras"], reg["preco_centavos"],
                     svc.obter_categoria_id(conn, reg["categoria"]), svc.obter_marca_id(conn, reg["marca"]),
                     reg["descricao"], momento, momento),
                )
                svc.registrar_historico(conn, cur.lastrowid, reg["nome"], reg["codigo_barras"], None,
                                        reg["preco_centavos"], "importacao", usuario)
                inseridos += 1
            elif status == "atualizar" and reg["linha"] in autorizadas:
                conn.execute("UPDATE produtos SET preco_centavos = ?, atualizado_em = ? WHERE id = ?",
                             (reg["preco_centavos"], agora(), reg["produto_id"]))
                svc.registrar_historico(conn, reg["produto_id"], reg["nome_atual"], reg["codigo_barras"],
                                        reg["preco_atual_centavos"], reg["preco_centavos"],
                                        "importacao", usuario)
                atualizados += 1
            else:  # 'igual' ou atualização não autorizada
                ignorados += 1
        cur = conn.execute(
            """INSERT INTO importacoes (arquivo, inseridos, atualizados, ignorados, erros,
                   erros_detalhe, usuario, criado_em) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (previa["arquivo"], inseridos, atualizados, ignorados, len(erros_detalhe),
             json.dumps(erros_detalhe, ensure_ascii=False), texto_opcional(usuario, 60), agora()),
        )
        importacao_id = cur.lastrowid

    cancelar(upload_dir, token)
    return {"importacao_id": importacao_id, "arquivo": previa["arquivo"], "inseridos": inseridos,
            "atualizados": atualizados, "ignorados": ignorados, "erros": len(erros_detalhe)}


def listar_importacoes(conn, limite=10):
    rows = conn.execute(
        "SELECT id, arquivo, inseridos, atualizados, ignorados, erros, usuario, criado_em "
        "FROM importacoes ORDER BY id DESC LIMIT ?", (limite,)
    ).fetchall()
    return [dict(r) for r in rows]


# --------------------------------------------------------------------------- arquivos gerados
def relatorio_erros_csv(erros):
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(["Linha da planilha", "Nome do produto", "Código de barras", "Preço informado", "Problema"])
    for e in erros:
        w.writerow([e.get("linha"), e.get("nome") or "", e.get("codigo_barras") or "",
                    e.get("preco") or "", " | ".join(e.get("erros") or [])])
    return ("﻿" + buf.getvalue()).encode("utf-8")  # BOM para o Excel abrir com acentos


def erros_da_previa(registros):
    return [{"linha": r["linha"], "nome": r.get("nome"), "codigo_barras": r.get("codigo_barras"),
             "preco": r.get("preco_texto"), "erros": r["erros"]}
            for r in registros if r["status"] in ("erro", "duplicado")]


def erros_da_importacao(conn, importacao_id):
    row = conn.execute("SELECT erros_detalhe FROM importacoes WHERE id = ?", (importacao_id,)).fetchone()
    if row is None:
        raise ErroValidacao("Importação não encontrada.")
    return json.loads(row["erros_detalhe"] or "[]")


def modelo_xlsx():
    wb = Workbook()
    ws = wb.active
    ws.title = "Produtos"
    ws.append(COLUNAS_MODELO)
    for i, largura in enumerate([45, 20, 12, 20, 20, 40], start=1):
        ws.column_dimensions[chr(64 + i)].width = largura
        cel = ws.cell(row=1, column=i)
        cel.font = Font(bold=True, color="FFFFFF")
        cel.fill = PatternFill("solid", fgColor="2563EB")
    # Código de barras como texto, para o Excel não converter em notação científica
    for linha in range(2, 2001):
        ws.cell(row=linha, column=2).number_format = "@"
    ws.freeze_panes = "A2"
    info = wb.create_sheet("Instruções")
    for linha in [
        ["Como preencher"],
        ["Preencha a aba 'Produtos' a partir da linha 2. Uma linha por produto."],
        ["Obrigatórios: Nome do produto, Código de barras e Preço."],
        ["Opcionais: Categoria, Marca e Descrição."],
        ["Código de barras: somente números (EAN-13, EAN-8, UPC-A, GTIN-14 ou código interno de 3 a 7 dígitos)."],
        ["Preço: use vírgula ou ponto para os centavos. Ex.: 6,99  ou  R$ 6,99  ou  6.99"],
        ["Produtos já cadastrados não são alterados sem a sua confirmação na tela de prévia."],
    ]:
        info.append(linha)
    info.column_dimensions["A"].width = 110
    info["A1"].font = Font(bold=True, size=13)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def modelo_csv():
    buf = io.StringIO()
    csv.writer(buf, delimiter=";").writerow(COLUNAS_MODELO)
    return ("﻿" + buf.getvalue()).encode("utf-8")
