"""Testes automatizados de ponta a ponta (API + banco + arquivos).

Executar:  .venv\\Scripts\\python.exe -m unittest discover -s tests -v
Cada teste usa uma pasta temporária — o banco real nunca é tocado.
"""
import csv
import io
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime, timedelta

from openpyxl import Workbook, load_workbook

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import database  # noqa: E402
from app import create_app  # noqa: E402
from services import backup as svc_backup  # noqa: E402
from services import importacao as svc_import  # noqa: E402
from services import usuarios as svc_usuarios  # noqa: E402
from services.validacao import converter_preco, digito_verificador_gtin, ErroValidacao, validar_codigo_barras  # noqa: E402


def gtin(corpo):
    return corpo + str(digito_verificador_gtin(corpo))


COD_A = gtin("789100000001")
COD_B = gtin("789100000002")
COD_C = gtin("789100000003")
COD_D = gtin("789100000004")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="precos_teste_")
        self.cfg = {
            "TESTING": True,
            "DATA_DIR": self.tmp,
            "DATABASE": os.path.join(self.tmp, "data", "precos.db"),
            "BACKUP_DIR": os.path.join(self.tmp, "backups"),
            "UPLOAD_DIR": os.path.join(self.tmp, "uploads"),
            "BACKUP_SCHEDULER": False,
        }
        self.app = create_app(self.cfg)
        conn = database.connect(self.cfg["DATABASE"])
        svc_usuarios.criar(conn, "Maria", "senha-admin", "admin")
        svc_usuarios.criar(conn, "joao", "senha-func", "funcionario")
        conn.close()
        self.c = self.cliente_logado("Maria", "senha-admin")

    def cliente_logado(self, nome, senha, app=None):
        c = (app or self.app).test_client()
        c.environ_base["HTTP_X_REQUESTED_WITH"] = "fetch"
        r = c.post("/api/auth/entrar", json={"nome": nome, "senha": senha})
        self.assertEqual(r.status_code, 200, r.json)
        return c

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def criar(self, codigo=COD_A, nome="Arroz Tipo 1 5kg", preco="25,90", **extra):
        return self.c.post("/api/produtos", json={"codigo_barras": codigo, "nome": nome, "preco": preco, **extra})

    def db(self):
        conn = sqlite3.connect(self.cfg["DATABASE"])
        conn.row_factory = sqlite3.Row
        return conn


class TestValidacao(unittest.TestCase):
    def test_precos(self):
        self.assertEqual(converter_preco("R$ 6,99"), 699)
        self.assertEqual(converter_preco("1.234,56"), 123456)
        self.assertEqual(converter_preco("6.99"), 699)
        self.assertEqual(converter_preco(6.99), 699)
        self.assertEqual(converter_preco(0.1 + 0.2), 30)
        for invalido in ("", "abc", "-5", "0", "0,00", None, "1,2,3x"):
            with self.assertRaises(ErroValidacao, msg=invalido):
                converter_preco(invalido)

    def test_codigos(self):
        self.assertEqual(validar_codigo_barras("7898931577202"), "7898931577202")  # EAN-13
        self.assertEqual(validar_codigo_barras("78934115"), "78934115")  # EAN-8
        self.assertEqual(validar_codigo_barras(" 7898931577202 "), "7898931577202")
        self.assertEqual(validar_codigo_barras("1234"), "1234")  # código interno
        for invalido in ("7898931577203", "abc123", "", "12", "789199130646"):
            with self.assertRaises(ErroValidacao, msg=invalido):
                validar_codigo_barras(invalido)


class TestProdutos(Base):
    def test_cadastro_e_consulta(self):
        r = self.criar(categoria="Mercearia", marca="Tio João", descricao="Pacote")
        self.assertEqual(r.status_code, 201, r.json)
        p = r.json["produto"]
        self.assertEqual(p["preco_centavos"], 2590)
        self.assertEqual(p["categoria"], "Mercearia")
        # consulta por código (leitor físico/câmera enviam o mesmo texto)
        r = self.c.get(f"/api/consulta?termo={COD_A}")
        self.assertEqual(r.json["tipo"], "produto")
        self.assertEqual(r.json["produto"]["nome"], "Arroz Tipo 1 5kg")
        # consulta por nome
        self.assertEqual(self.c.get("/api/consulta?termo=arroz").json["tipo"], "produto")
        # primeiro evento de preço registrado
        h = self.c.get("/api/historico").json
        self.assertEqual(h["total"], 1)
        self.assertIsNone(h["itens"][0]["preco_anterior_centavos"])
        self.assertEqual(h["itens"][0]["usuario"], "Maria")  # usuário logado

    def test_upc_e_ean_equivalentes(self):
        upc = gtin("03600029145")  # UPC-A (12)
        self.assertEqual(self.criar(codigo=upc).status_code, 201)
        r = self.c.get("/api/consulta?termo=0" + upc)  # mesmo produto lido como EAN-13
        self.assertEqual(r.json["tipo"], "produto")
        self.assertEqual(self.criar(codigo="0" + upc, nome="Outro").status_code, 409)

    def test_validacoes_cadastro(self):
        self.assertEqual(self.criar().status_code, 201)
        dup = self.criar(nome="Outro nome")
        self.assertEqual(dup.status_code, 409)
        self.assertIn("Já existe", dup.json["erro"])
        r = self.criar(codigo="123x", nome="", preco="-1")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(set(r.json["campos"]), {"codigo_barras", "nome", "preco"})
        self.assertEqual(self.criar(codigo=COD_B, preco="abc").status_code, 400)
        self.assertEqual(self.criar(codigo="7898931577203").status_code, 400)  # dígito errado

    def test_nao_encontrado_registra(self):
        r = self.c.get(f"/api/consulta?termo={COD_D}")
        self.assertEqual(r.json["tipo"], "nao_encontrado")
        d = self.c.get("/api/dashboard").json
        self.assertEqual(d["total_consultas"], 1)
        self.assertEqual(d["nao_encontrados"][0]["codigo"], COD_D)
        self.criar(codigo=COD_D)  # depois de cadastrado, sai da lista de pendentes
        self.assertEqual(self.c.get("/api/dashboard").json["nao_encontrados"], [])

    def test_alterar_preco_e_historico(self):
        pid = self.criar().json["produto"]["id"]
        sem = self.c.post(f"/api/produtos/{pid}/preco", json={"preco": "27,50"})
        self.assertEqual(sem.status_code, 400)  # sem confirmação
        r = self.c.post(f"/api/produtos/{pid}/preco", json={"preco": "27,50", "confirmado": True, "preco_atual_centavos": 2590})
        self.assertEqual(r.status_code, 200, r.json)
        self.assertEqual(r.json["produto"]["preco_centavos"], 2750)
        # concorrência: preço esperado desatualizado
        r = self.c.post(f"/api/produtos/{pid}/preco", json={"preco": "30", "confirmado": True, "preco_atual_centavos": 2590})
        self.assertEqual(r.status_code, 409)
        self.c.post(f"/api/produtos/{pid}/preco", json={"preco": "24,00", "confirmado": True})
        hist = self.c.get(f"/api/historico/produto/{COD_A}").json["itens"]
        self.assertEqual([h["preco_novo_centavos"] for h in hist], [2590, 2750, 2400])
        self.assertEqual(hist[1]["diferenca_centavos"], 160)
        self.assertAlmostEqual(hist[1]["percentual"], 6.18, places=2)
        self.assertEqual(self.c.get("/api/historico?tipo=aumento").json["total"], 1)
        self.assertEqual(self.c.get("/api/historico?tipo=reducao").json["total"], 1)
        st = self.c.get("/api/historico/estatisticas").json
        self.assertEqual((st["aumentos"], st["reducoes"]), (1, 1))
        self.assertEqual(st["maiores_alteracoes"][0]["codigo_barras"], COD_A)
        hoje = datetime.now().strftime("%Y-%m-%d")
        ontem = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
        self.assertEqual(self.c.get(f"/api/historico?inicio={hoje}&fim={hoje}").json["total"], 3)
        self.assertEqual(self.c.get(f"/api/historico?inicio={ontem}&fim={ontem}").json["total"], 0)
        csvr = self.c.get("/api/historico/exportar.csv")
        self.assertIn("Arroz", csvr.data.decode("utf-8-sig"))

    def test_editar_dados(self):
        pid = self.criar().json["produto"]["id"]
        self.criar(codigo=COD_B, nome="Feijão")
        r = self.c.put(f"/api/produtos/{pid}", json={"nome": "Arroz Branco 5kg", "categoria": "Grãos", "marca": "X", "preco": "26,00"})
        self.assertEqual(r.status_code, 200, r.json)
        self.assertEqual(r.json["produto"]["categoria"], "Grãos")
        self.assertEqual(self.c.get(f"/api/historico/produto/{COD_A}").json["itens"][-1]["preco_novo_centavos"], 2600)
        self.assertEqual(self.c.put(f"/api/produtos/{pid}", json={"codigo_barras": COD_B}).status_code, 400)

    def test_listagem_filtros_paginacao(self):
        for i in range(30):
            self.criar(codigo=gtin(f"78920000{i:04d}"), nome=f"Produto {i:02d}", preco=f"{i + 1},00",
                       categoria="Limpeza" if i % 2 else "Bebidas")
        d = self.c.get("/api/produtos?por_pagina=10&pagina=2").json
        self.assertEqual((d["total"], d["paginas"], len(d["itens"])), (30, 3, 10))
        self.assertEqual(self.c.get("/api/produtos?q=Produto 07").json["total"], 1)
        self.assertEqual(self.c.get("/api/produtos?q=78920000001").json["total"], 10)  # prefixo do código
        cats = {c["nome"]: c["id"] for c in self.c.get("/api/categorias").json["itens"]}
        self.assertEqual(self.c.get(f"/api/produtos?categoria={cats['Limpeza']}").json["total"], 15)
        caro = self.c.get("/api/produtos?ordem=preco&direcao=desc").json["itens"][0]
        self.assertEqual(caro["preco_centavos"], 3000)

    def test_exclusao_preserva_historico(self):
        pid = self.criar().json["produto"]["id"]
        self.assertEqual(self.c.delete(f"/api/produtos/{pid}", json={}).status_code, 400)
        self.assertEqual(self.c.delete(f"/api/produtos/{pid}", json={"confirmar_codigo": COD_A}).status_code, 200)
        self.assertEqual(self.c.get(f"/api/produtos/{pid}").status_code, 404)
        h = self.c.get("/api/historico").json["itens"]
        self.assertEqual(len(h), 1)
        self.assertIsNone(h[0]["produto_id"])
        # o banco bloqueia apagar histórico
        conn = self.db()
        with self.assertRaises(sqlite3.DatabaseError):
            conn.execute("DELETE FROM historico_precos")
        conn.close()

    def test_paginas_html(self):
        pid = self.criar().json["produto"]["id"]
        for url in ("/", "/consultar", "/cadastrar", "/produtos", "/alterar-preco", f"/produtos/{pid}/editar",
                    "/historico", "/importar", "/backup", "/static/vendor/zxing.min.js", "/static/vendor/chart.umd.min.js"):
            self.assertEqual(self.c.get(url).status_code, 200, url)
        self.assertEqual(self.c.get("/produtos/9999/editar").status_code, 404)


class TestImportacao(Base):
    def _xlsx(self, linhas, cab=svc_import.COLUNAS_MODELO):
        wb = Workbook()
        ws = wb.active
        ws.append(cab)
        for l in linhas:
            ws.append(l)
        buf = io.BytesIO()
        wb.save(buf)
        return buf.getvalue()

    def _enviar(self, conteudo, nome):
        return self.c.post("/api/importacao/previa", data={"arquivo": (io.BytesIO(conteudo), nome)},
                           content_type="multipart/form-data")

    def test_xlsx_completo(self):
        self.criar(codigo=COD_A, preco="10,00")  # existente com preço diferente
        self.criar(codigo=COD_B, nome="Feijão", preco="8,00")  # existente sem alteração
        dados = self._xlsx([
            ["Arroz", int(COD_A), 12.5, "Grãos", None, None],
            ["Feijão", COD_B, "8,00", None, None, None],
            ["Leite", COD_C, "R$ 4,99", "Laticínios", "Itambé", "1L"],
            ["Leite repetido", COD_C, "5,00", None, None, None],
            ["", COD_D, "3,00", None, None, None],
            ["Código ruim", "7898931577203", "3,00", None, None, None],
            ["Preço ruim", gtin("789100000009"), "-2", None, None, None],
            [None, None, None, None, None, None],
        ])
        r = self._enviar(dados, "produtos.xlsx")
        self.assertEqual(r.status_code, 200, r.json)
        p = r.json
        self.assertEqual(p["contagem"], {"novo": 1, "atualizar": 1, "igual": 1, "erro": 3, "duplicado": 1})
        # nada gravado ainda
        self.assertEqual(self.c.get("/api/produtos").json["total"], 2)
        erros_previa = self.c.get(f"/api/importacao/previa/{p['token']}/erros.csv").data.decode("utf-8-sig")
        self.assertIn("repetido", erros_previa)
        # confirma SEM autorizar atualização: o preço existente não muda
        linha_arroz = next(x["linha"] for x in p["registros"] if x["status"] == "atualizar")
        rel = self.c.post("/api/importacao/confirmar", json={"token": p["token"], "atualizar_linhas": []}).json
        self.assertEqual((rel["inseridos"], rel["atualizados"], rel["ignorados"], rel["erros"]), (1, 0, 2, 4))
        self.assertEqual(self.c.get(f"/api/produtos/codigo/{COD_A}").json["produto"]["preco_centavos"], 1000)
        leite = self.c.get(f"/api/produtos/codigo/{COD_C}").json["produto"]
        self.assertEqual((leite["preco_centavos"], leite["marca"], leite["categoria"]), (499, "Itambé", "Laticínios"))
        rel_csv = self.c.get(f"/api/importacao/{rel['importacao_id']}/erros.csv").data.decode("utf-8-sig")
        self.assertEqual(len(list(csv.reader(io.StringIO(rel_csv), delimiter=";"))), 5)
        # token já utilizado
        self.assertEqual(self.c.post("/api/importacao/confirmar", json={"token": p["token"]}).status_code, 400)

        # segunda importação: agora autoriza a atualização
        p2 = self._enviar(dados, "produtos.xlsx").json
        linha_arroz = next(x["linha"] for x in p2["registros"] if x["status"] == "atualizar")
        rel2 = self.c.post("/api/importacao/confirmar", json={"token": p2["token"], "atualizar_linhas": [linha_arroz]}).json
        self.assertEqual(rel2["atualizados"], 1)
        self.assertEqual(rel2["inseridos"], 0)
        self.assertEqual(self.c.get(f"/api/produtos/codigo/{COD_A}").json["produto"]["preco_centavos"], 1250)
        hist = self.c.get(f"/api/historico/produto/{COD_A}").json["itens"]
        self.assertEqual(hist[-1]["origem"], "importacao")
        self.assertEqual(hist[-1]["preco_anterior_centavos"], 1000)

    def test_csv_formato_da_loja(self):
        """Mesmo formato do arquivo real da loja: ';', Windows-1252, 'R$ 6,99', coluna Observação."""
        texto = ("Produto;Código de barras;Preço (R$);Observação\n"
                 "Biscoitinho de Queijo 100g;7898931577202;R$ 6,99;\n"
                 "Cerveja Lata 269ml;789199130646;R$ 5,50;\n"
                 "Sol Garrafa 330ml;78934115;R$ 7,29;gelada\n")
        r = self._enviar(texto.encode("cp1252"), "produtos.csv")
        self.assertEqual(r.status_code, 200, r.json)
        self.assertEqual(r.json["contagem"]["novo"], 2)
        self.assertEqual(r.json["contagem"]["erro"], 1)
        rel = self.c.post("/api/importacao/confirmar", json={"token": r.json["token"]}).json
        self.assertEqual(rel["inseridos"], 2)
        sol = self.c.get("/api/produtos/codigo/78934115").json["produto"]
        self.assertEqual((sol["preco_centavos"], sol["descricao"]), (729, "gelada"))
        self.assertEqual(self.c.get("/api/consulta?termo=Biscoitinho").json["produto"]["preco_centavos"], 699)

    def test_csv_utf8_virgula(self):
        texto = "Nome do produto,Código de barras,Preço,Categoria\nÁgua 500ml,%s,\"2,50\",Bebidas\n" % COD_A
        r = self._enviar(texto.encode("utf-8-sig"), "a.csv")
        self.assertEqual(r.json["contagem"]["novo"], 1, r.json)

    def test_arquivos_invalidos(self):
        self.assertIn("Formato", self._enviar(b"abc", "x.pdf").json["erro"])
        self.assertIn("Excel", self._enviar(b"nao e zip", "x.xlsx").json["erro"])
        self.assertIn("Estrutura", self._enviar("a;b;c\n1;2;3\n".encode(), "x.csv").json["erro"])
        self.assertIn("vazio", self._enviar(b"", "x.csv").json["erro"])
        self.assertEqual(self.c.post("/api/importacao/previa").status_code, 400)

    def test_cancelar(self):
        p = self._enviar(self._xlsx([["Arroz", COD_A, "5", None, None, None]]), "a.xlsx").json
        self.assertEqual(self.c.post("/api/importacao/cancelar", json={"token": p["token"]}).status_code, 200)
        self.assertEqual(self.c.post("/api/importacao/confirmar", json={"token": p["token"]}).status_code, 400)
        self.assertEqual(self.c.get("/api/produtos").json["total"], 0)

    def test_transacao_falha_nao_grava_nada(self):
        p = self._enviar(self._xlsx([["Produto A", COD_A, "5", None, None, None], ["Produto B", COD_B, "6", None, None, None],
                                     ["Produto C", COD_C, "7", None, None, None]]), "a.xlsx").json
        self.assertEqual(p["contagem"]["novo"], 3)
        with self.app.app_context():
            from database import get_db
            with self.assertRaises(RuntimeError):
                svc_import.confirmar(get_db(), self.cfg["UPLOAD_DIR"], p["token"], falhar_na_linha=4)
        self.assertEqual(self.c.get("/api/produtos").json["total"], 0)
        self.assertEqual(self.c.get("/api/historico").json["total"], 0)
        # a prévia continua disponível para tentar de novo
        self.assertEqual(self.c.post("/api/importacao/confirmar", json={"token": p["token"]}).json["inseridos"], 3)

    def test_modelos(self):
        r = self.c.get("/api/importacao/modelo.xlsx")
        ws = load_workbook(io.BytesIO(r.data)).active
        self.assertEqual([c.value for c in ws[1]], svc_import.COLUNAS_MODELO)
        valores = [c.value for linha in ws.iter_rows(min_row=2) for c in linha]
        self.assertTrue(all(v is None for v in valores))  # sem dados fictícios
        self.assertIn("Código de barras", self.c.get("/api/importacao/modelo.csv").data.decode("utf-8-sig"))


class TestBackup(Base):
    def test_backup_manual_download_restauracao(self):
        self.criar(codigo=COD_A)
        pid = self.criar(codigo=COD_B, nome="Feijão", categoria="Grãos", marca="Camil").json["produto"]["id"]
        self.c.post(f"/api/produtos/{pid}/preco", json={"preco": "9,99", "confirmado": True})
        r = self.c.post("/api/backup")
        self.assertEqual(r.status_code, 201, r.json)
        nome = r.json["backup"]["arquivo"]
        self.assertEqual(r.json["backup"]["resumo"], {"produtos": 2, "historico": 3, "categorias": 1})
        # download
        dl = self.c.get(f"/api/backup/{nome}/download")
        self.assertEqual(dl.status_code, 200)
        self.assertTrue(dl.data.startswith(b"SQLite format 3\x00"))
        dl.close()
        # path traversal bloqueado
        self.assertEqual(self.c.get("/api/backup/..%2Fdata%2Fprecos.db/download").status_code, 404)

        # muda os dados depois do backup
        self.criar(codigo=COD_C, nome="Leite")
        self.c.delete(f"/api/produtos/{pid}", json={"confirmar_codigo": COD_B})
        self.assertEqual(self.c.get("/api/produtos").json["total"], 2)

        self.assertEqual(self.c.post(f"/api/backup/{nome}/restaurar", json={}).status_code, 400)  # sem confirmação
        r = self.c.post(f"/api/backup/{nome}/restaurar", json={"confirmar": "RESTAURAR"})
        self.assertEqual(r.status_code, 200, r.json)
        self.assertTrue(r.json["copia_seguranca"].endswith("_pre-restauracao.db"))
        # integridade após restaurar
        prods = {p["codigo_barras"]: p for p in self.c.get("/api/produtos").json["itens"]}
        self.assertEqual(set(prods), {COD_A, COD_B})
        self.assertEqual((prods[COD_B]["preco_centavos"], prods[COD_B]["marca"], prods[COD_B]["categoria"]), (999, "Camil", "Grãos"))
        self.assertEqual(self.c.get("/api/historico").json["total"], 3)
        conn = self.db()
        self.assertEqual(conn.execute("PRAGMA integrity_check").fetchone()[0], "ok")
        self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(), [])
        conn.close()
        # a cópia de segurança contém o estado anterior (com o Leite)
        tipos = [b["tipo"] for b in self.c.get("/api/backup").json["backups"]]
        self.assertIn("pre-restauracao", tipos)
        seg = os.path.join(self.cfg["BACKUP_DIR"], r.json["copia_seguranca"])
        self.assertEqual(svc_backup.verificar_arquivo(seg)["produtos"], 2)

    def test_backup_corrompido_rejeitado(self):
        self.criar()
        os.makedirs(self.cfg["BACKUP_DIR"], exist_ok=True)
        ruim = "backup_20260101_120000_manual.db"
        with open(os.path.join(self.cfg["BACKUP_DIR"], ruim), "wb") as f:
            f.write(b"isto nao e um banco")
        r = self.c.post(f"/api/backup/{ruim}/restaurar", json={"confirmar": "RESTAURAR"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("SQLite", r.json["erro"])
        # banco truncado no meio
        bom = self.c.post("/api/backup").json["backup"]["arquivo"]
        with open(os.path.join(self.cfg["BACKUP_DIR"], bom), "rb") as f:
            dados = f.read()
        trunc = "backup_20260101_120001_manual.db"
        with open(os.path.join(self.cfg["BACKUP_DIR"], trunc), "wb") as f:
            f.write(dados[: len(dados) // 2])
        self.assertEqual(self.c.post(f"/api/backup/{trunc}/restaurar", json={"confirmar": "RESTAURAR"}).status_code, 400)
        # sqlite válido mas de outro sistema
        outro = os.path.join(self.tmp, "outro.db")
        sqlite3.connect(outro).execute("CREATE TABLE x (a)").connection.commit()
        with open(outro, "rb") as f:
            r = self.c.post("/api/backup/enviar", data={"arquivo": (f, "outro.db")}, content_type="multipart/form-data")
        self.assertEqual(r.status_code, 400)
        self.assertIn("tabelas ausentes", r.json["erro"])
        self.assertEqual(self.c.get("/api/produtos").json["total"], 1)  # dados intactos

    def test_enviar_backup_valido(self):
        self.criar()
        nome = self.c.post("/api/backup").json["backup"]["arquivo"]
        caminho = os.path.join(self.cfg["BACKUP_DIR"], nome)
        with open(caminho, "rb") as f:
            r = self.c.post("/api/backup/enviar", data={"arquivo": (io.BytesIO(f.read()), "meu.db")}, content_type="multipart/form-data")
        self.assertEqual(r.status_code, 200, r.json)
        self.assertTrue(r.json["arquivo"].endswith("_enviado.db"))

    def test_backup_automatico_e_retencao(self):
        self.criar()
        db, pasta = self.cfg["DATABASE"], self.cfg["BACKUP_DIR"]
        b1 = svc_backup.executar_se_necessario(db, pasta)  # nenhum automático ainda -> cria
        self.assertIsNotNone(b1)
        self.assertIsNone(svc_backup.executar_se_necessario(db, pasta))  # ainda não venceu o prazo
        # simula backups automáticos antigos + um manual antigo
        for i in range(6):
            d = (datetime.now() - timedelta(days=10 - i)).strftime("%Y%m%d_%H%M%S")
            shutil.copy(os.path.join(pasta, b1["arquivo"]), os.path.join(pasta, f"backup_{d}_auto.db"))
        manual_antigo = (datetime.now() - timedelta(days=30)).strftime("backup_%Y%m%d_%H%M%S_manual.db")
        shutil.copy(os.path.join(pasta, b1["arquivo"]), os.path.join(pasta, manual_antigo))
        r = self.c.put("/api/backup/configuracao", json={"ativo": True, "frequencia_horas": 1, "manter_copias": 3})
        self.assertEqual(r.status_code, 200, r.json)
        lista = self.c.get("/api/backup").json["backups"]
        self.assertEqual(len([b for b in lista if b["tipo"] == "auto"]), 3)
        self.assertIn(manual_antigo, [b["arquivo"] for b in lista])  # manual nunca é apagado
        self.assertIn(b1["arquivo"], [b["arquivo"] for b in lista])  # os mais recentes ficam
        # vencido o prazo, cria outro
        for b in lista:
            if b["tipo"] == "auto":
                os.remove(os.path.join(pasta, b["arquivo"]))
        antigo = (datetime.now() - timedelta(hours=2)).strftime("backup_%Y%m%d_%H%M%S_auto.db")
        shutil.copy(os.path.join(pasta, manual_antigo), os.path.join(pasta, antigo))
        self.assertIsNotNone(svc_backup.executar_se_necessario(db, pasta))
        # desativado: não cria
        self.c.put("/api/backup/configuracao", json={"ativo": False, "frequencia_horas": 1, "manter_copias": 3})
        self.assertIsNone(svc_backup.executar_se_necessario(db, pasta))
        self.assertEqual(self.c.put("/api/backup/configuracao", json={"ativo": True, "frequencia_horas": 0, "manter_copias": 3}).status_code, 400)

    def test_agendador_em_thread(self):
        self.criar()
        ag = svc_backup.Agendador(self.cfg["DATABASE"], self.cfg["BACKUP_DIR"], intervalo=0.2)
        import time
        orig = time.sleep
        try:
            svc_backup.time.sleep = lambda s: None  # pula a espera inicial
            ag.start()
            for _ in range(50):
                if svc_backup.listar_backups(self.cfg["BACKUP_DIR"]):
                    break
                orig(0.1)
        finally:
            ag.parar()
            svc_backup.time.sleep = orig
            ag.join(2)
        self.assertEqual(svc_backup.listar_backups(self.cfg["BACKUP_DIR"])[0]["tipo"], "auto")


class TestAcesso(Base):
    def test_sem_login_bloqueado(self):
        anon = self.app.test_client()
        r = anon.get("/")
        self.assertEqual(r.status_code, 302)
        self.assertIn("/entrar", r.headers["Location"])
        self.assertEqual(anon.get("/api/produtos").status_code, 401)
        self.assertEqual(anon.get("/api/backup/x/download").status_code, 401)
        self.assertEqual(anon.get("/entrar").status_code, 200)
        self.assertEqual(anon.get("/static/css/style.css").status_code, 200)

    def test_csrf_exige_cabecalho(self):
        c = self.app.test_client()
        c.post("/api/auth/entrar", json={"nome": "Maria", "senha": "senha-admin"})
        r = c.post("/api/produtos", json={"codigo_barras": COD_A, "nome": "Teste", "preco": "1"})
        self.assertEqual(r.status_code, 403)
        r = c.post("/api/produtos", json={"codigo_barras": COD_A, "nome": "Teste", "preco": "1"},
                   headers={"X-Requested-With": "fetch"})
        self.assertEqual(r.status_code, 201)

    def test_senha_errada_e_bloqueio(self):
        c = self.app.test_client()
        c.environ_base["HTTP_X_REQUESTED_WITH"] = "fetch"
        for _ in range(5):
            self.assertEqual(c.post("/api/auth/entrar", json={"nome": "joao", "senha": "errada"}).status_code, 401)
        r = c.post("/api/auth/entrar", json={"nome": "joao", "senha": "senha-func"})
        self.assertEqual(r.status_code, 429)  # bloqueado mesmo com a senha certa
        svc_usuarios.limpar_falhas("joao", "127.0.0.1")

    def test_funcionario_sem_acesso_administrativo(self):
        f = self.cliente_logado("joao", "senha-func")
        pid = self.criar().json["produto"]["id"]
        # funcionário SÓ consulta preços
        r = f.get(f"/api/consulta?termo={COD_A}")
        self.assertEqual((r.status_code, r.json["produto"]["preco_centavos"]), (200, 2590))
        self.assertEqual(f.get(f"/api/produtos/{pid}").status_code, 200)  # escolher item na lista de resultados
        self.assertEqual(f.get("/consultar").status_code, 200)
        r = f.get("/")  # sem página inicial: vai direto para a consulta
        self.assertEqual(r.status_code, 302)
        self.assertTrue(r.headers["Location"].endswith("/consultar"))
        bloqueados_get = ["/cadastrar", "/produtos", "/alterar-preco", f"/produtos/{pid}/editar", "/historico",
                          "/importar", "/backup", "/usuarios", "/api/produtos", "/api/dashboard", "/api/historico",
                          "/api/categorias", "/api/backup", "/api/usuarios", "/api/importacao/historico",
                          "/api/historico/exportar.csv"]
        for url in bloqueados_get:
            self.assertEqual(f.get(url).status_code, 403, url)
        self.assertEqual(f.post("/api/produtos", json={"codigo_barras": COD_B, "nome": "Feijão", "preco": "8"}).status_code, 403)
        self.assertEqual(f.put(f"/api/produtos/{pid}", json={"categoria": "X"}).status_code, 403)
        self.assertEqual(f.post(f"/api/produtos/{pid}/preco", json={"preco": "30", "confirmado": True}).status_code, 403)
        self.assertEqual(f.delete(f"/api/produtos/{pid}", json={"confirmar_codigo": COD_A}).status_code, 403)
        self.assertEqual(f.post("/api/backup").status_code, 403)
        # nada mudou
        p = self.c.get(f"/api/produtos/{pid}").json["produto"]
        self.assertEqual((p["preco_centavos"], p["categoria"]), (2590, None))
        self.assertEqual(self.c.get("/api/produtos").json["total"], 1)
        # telas do funcionário sem itens de administrador
        menu = f.get("/consultar").data.split(b"<nav class=\"menu\">")[1].split(b"</nav>")[0]
        self.assertIn(b"Consultar produto", menu)
        for item in (b"In\xc3\xadcio", b"/cadastrar", b"/produtos", b"/historico", b"/backup", b"/usuarios"):
            self.assertNotIn(item, menu)
        admin_menu = self.c.get("/consultar").data.split(b"<nav class=\"menu\">")[1].split(b"</nav>")[0]
        self.assertIn(b"In\xc3\xadcio", admin_menu)
        self.assertEqual(self.c.get("/").status_code, 200)
        # pode trocar a própria senha
        self.assertEqual(f.post("/api/auth/senha", json={"senha_atual": "senha-func", "senha_nova": "senha-func2",
                                                         "senha_confirmacao": "senha-func2"}).status_code, 200)

    def test_gerenciar_usuarios(self):
        r = self.c.post("/api/usuarios", json={"nome": "ana", "senha": "123", "papel": "funcionario"})
        self.assertEqual(r.status_code, 400)  # senha curta
        uid = self.c.post("/api/usuarios", json={"nome": "ana", "senha": "123456"}).json["usuario"]["id"]
        self.assertEqual(self.c.post("/api/usuarios", json={"nome": "ANA", "senha": "123456"}).status_code, 400)
        ana = self.cliente_logado("ana", "123456")
        self.c.put(f"/api/usuarios/{uid}", json={"ativo": False})
        self.assertEqual(ana.get("/api/produtos").status_code, 401)  # bloqueado na hora
        # não pode ficar sem administrador
        admin_id = next(u["id"] for u in self.c.get("/api/usuarios").json["itens"] if u["nome"] == "Maria")
        self.assertEqual(self.c.put(f"/api/usuarios/{admin_id}", json={"papel": "funcionario"}).status_code, 400)
        # troca da própria senha
        self.assertEqual(self.c.post("/api/auth/senha", json={"senha_atual": "x", "senha_nova": "nova-senha", "senha_confirmacao": "nova-senha"}).status_code, 400)
        self.assertEqual(self.c.post("/api/auth/senha", json={"senha_atual": "senha-admin", "senha_nova": "nova-senha", "senha_confirmacao": "nova-senha"}).status_code, 200)
        self.cliente_logado("Maria", "nova-senha")

    def test_primeira_configuracao_com_codigo(self):
        tmp = tempfile.mkdtemp(prefix="precos_cfg_")
        try:
            cfg = {**self.cfg, "DATA_DIR": tmp, "DATABASE": os.path.join(tmp, "p.db"),
                   "BACKUP_DIR": os.path.join(tmp, "b"), "UPLOAD_DIR": os.path.join(tmp, "u")}
            app = create_app(cfg)
            c = app.test_client()
            c.environ_base["HTTP_X_REQUESTED_WITH"] = "fetch"
            self.assertIn("/configurar", c.get("/").headers["Location"])
            self.assertEqual(c.get("/configurar").status_code, 200)
            codigo = open(os.path.join(tmp, "codigo_configuracao.txt"), encoding="utf-8").read().strip()
            corpo = {"nome": "gerente", "senha": "123456", "senha_confirmacao": "123456"}
            self.assertEqual(c.post("/api/auth/configurar", json={**corpo, "codigo": "ERRADO"}).status_code, 400)
            r = c.post("/api/auth/configurar", json={**corpo, "codigo": codigo.lower()})
            self.assertEqual(r.status_code, 200, r.json)
            self.assertEqual(c.get("/api/produtos").status_code, 200)  # já entra logado
            self.assertFalse(os.path.exists(os.path.join(tmp, "codigo_configuracao.txt")))
            self.assertEqual(c.post("/api/auth/configurar", json={**corpo, "codigo": codigo}).status_code, 400)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_admin_provisorio_troca_obrigatoria(self):
        conn = database.connect(self.cfg["DATABASE"])
        u, senha = svc_usuarios.criar_admin_provisorio(conn, self.tmp, "gerente")
        conn.close()
        arquivo = svc_usuarios.arquivo_senha_inicial(self.tmp)
        self.assertIn(senha, open(arquivo, encoding="utf-8").read())
        c = self.app.test_client()
        c.environ_base["HTTP_X_REQUESTED_WITH"] = "fetch"
        r = c.post("/api/auth/entrar", json={"nome": "gerente", "senha": senha})
        self.assertEqual(r.json["proximo"], "/trocar-senha")
        self.assertEqual(c.get("/api/produtos").status_code, 403)  # bloqueado até trocar
        self.assertIn("/trocar-senha", c.get("/").headers["Location"])
        self.assertEqual(c.get("/trocar-senha").status_code, 200)
        self.assertEqual(c.post("/api/auth/senha", json={"senha_atual": senha, "senha_nova": senha, "senha_confirmacao": senha}).status_code, 400)
        r = c.post("/api/auth/senha", json={"senha_atual": senha, "senha_nova": "definitiva-1", "senha_confirmacao": "definitiva-1"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(c.get("/api/produtos").status_code, 200)
        self.assertFalse(os.path.exists(arquivo))
        # usuário criado pelo admin também troca a senha no 1º acesso
        self.c.post("/api/usuarios", json={"nome": "caixa1", "senha": "inicial1"})
        f = self.app.test_client()
        f.environ_base["HTTP_X_REQUESTED_WITH"] = "fetch"
        self.assertEqual(f.post("/api/auth/entrar", json={"nome": "caixa1", "senha": "inicial1"}).json["proximo"], "/trocar-senha")

    def test_redirecionamento_seguro(self):
        c = self.app.test_client()
        c.environ_base["HTTP_X_REQUESTED_WITH"] = "fetch"
        r = c.post("/api/auth/entrar", json={"nome": "Maria", "senha": "senha-admin", "proximo": "//site-malicioso.com"})
        self.assertEqual(r.json["proximo"], "/")

    def test_wsgi_hospedagem(self):
        """O arquivo wsgi.py (usado na hospedagem) carrega e responde, em processo separado."""
        import subprocess
        raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        env = {**os.environ, "PRECOS_DATA_DIR": self.tmp, "PRECOS_DATABASE": self.cfg["DATABASE"],
               "PRECOS_BACKUP_DIR": self.cfg["BACKUP_DIR"], "PRECOS_UPLOAD_DIR": self.cfg["UPLOAD_DIR"]}
        codigo = ("from wsgi import application as a; c = a.test_client(); "
                  "r = c.get('/entrar', headers={'X-Forwarded-Proto': 'https'}); "
                  "print(r.status_code, a.config['SESSION_COOKIE_SECURE'])")
        out = subprocess.run([sys.executable, "-c", codigo], cwd=raiz, env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(out.stdout.strip(), "200 True", out.stderr)


class TestPersistencia(Base):
    def test_dados_sobrevivem_reinicio(self):
        pid = self.criar().json["produto"]["id"]
        self.c.post(f"/api/produtos/{pid}/preco", json={"preco": "30", "confirmado": True})
        self.c.get(f"/api/consulta?termo={COD_A}")
        del self.c, self.app
        app2 = create_app(self.cfg)  # "reinicia" a aplicação com o mesmo banco
        c2 = self.cliente_logado("Maria", "senha-admin", app2)
        self.assertEqual(c2.get(f"/api/consulta?termo={COD_A}").json["produto"]["preco_centavos"], 3000)
        d = c2.get("/api/dashboard").json
        self.assertEqual((d["total_produtos"], d["total_alteracoes"], d["total_consultas"]), (1, 1, 2))


if __name__ == "__main__":
    unittest.main()
