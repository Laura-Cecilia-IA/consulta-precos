"""Validações e conversões compartilhadas (back-end).

O front-end faz as mesmas verificações para dar retorno imediato, mas a
regra definitiva é sempre esta aqui.
"""
import re
import unicodedata
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

PRECO_MAXIMO_CENTAVOS = 100_000_000  # R$ 1.000.000,00
GTIN_TAMANHOS = (8, 12, 13, 14)
INTERNO_MAX = 7  # códigos internos da loja (ex.: hortifruti) com até 7 dígitos


class ErroValidacao(ValueError):
    """Erro de regra de negócio com mensagem amigável para o usuário."""

    def __init__(self, mensagem, campo=None):
        super().__init__(mensagem)
        self.mensagem = mensagem
        self.campo = campo


def digito_verificador_gtin(corpo: str) -> int:
    """Calcula o dígito verificador GTIN (EAN-8, UPC-A, EAN-13, GTIN-14)."""
    total = 0
    for i, ch in enumerate(reversed(corpo)):
        total += int(ch) * (3 if i % 2 == 0 else 1)
    return (10 - total % 10) % 10


def limpar_codigo(valor) -> str:
    if valor is None:
        return ""
    if isinstance(valor, float) and valor.is_integer():  # célula numérica do Excel
        valor = int(valor)
    return re.sub(r"[\s\-.]", "", str(valor)).strip()


def validar_codigo_barras(valor) -> str:
    """Retorna o código normalizado ou lança ErroValidacao."""
    codigo = limpar_codigo(valor)
    if not codigo:
        raise ErroValidacao("Informe o código de barras.", "codigo_barras")
    if not codigo.isdigit():
        raise ErroValidacao("O código de barras deve conter apenas números.", "codigo_barras")
    n = len(codigo)
    if n in GTIN_TAMANHOS:
        if digito_verificador_gtin(codigo[:-1]) != int(codigo[-1]):
            raise ErroValidacao(
                f"Código de barras inválido: o dígito verificador não confere ({n} dígitos).",
                "codigo_barras",
            )
        return codigo
    if 3 <= n <= INTERNO_MAX:
        return codigo  # código interno da loja
    raise ErroValidacao(
        "Código de barras inválido: use EAN-13, EAN-8, UPC-A (12), GTIN-14 "
        "ou um código interno de 3 a 7 dígitos.",
        "codigo_barras",
    )


def variantes_codigo(codigo: str):
    """UPC-A (12) e EAN-13 iniciado por 0 representam o mesmo produto."""
    v = [codigo]
    if len(codigo) == 12:
        v.append("0" + codigo)
    elif len(codigo) == 13 and codigo.startswith("0"):
        v.append(codigo[1:])
    return v


def converter_preco(valor) -> int:
    """Converte 'R$ 1.234,56', '6,99', '6.99', 6.99 ... para centavos (int)."""
    if valor is None or (isinstance(valor, str) and not valor.strip()):
        raise ErroValidacao("Informe o preço.", "preco")
    if isinstance(valor, bool):
        raise ErroValidacao("Preço inválido.", "preco")
    try:
        if isinstance(valor, (int, float, Decimal)):
            dec = Decimal(str(valor))
        else:
            texto = str(valor).strip().replace("R$", "").replace(" ", "").replace(" ", "")
            if texto.startswith("-"):
                raise ErroValidacao("O preço não pode ser negativo.", "preco")
            if not re.fullmatch(r"[\d.,]+", texto):
                raise ErroValidacao(f"Preço inválido: '{valor}'.", "preco")
            if "," in texto:  # formato brasileiro: 1.234,56
                texto = texto.replace(".", "").replace(",", ".")
            elif texto.count(".") > 1:  # 1.234.567 (milhar)
                texto = texto.replace(".", "")
            dec = Decimal(texto)
    except (InvalidOperation, ValueError) as exc:
        if isinstance(exc, ErroValidacao):
            raise
        raise ErroValidacao(f"Preço inválido: '{valor}'.", "preco")
    if dec.is_nan() or dec.is_infinite():
        raise ErroValidacao("Preço inválido.", "preco")
    if dec < 0:
        raise ErroValidacao("O preço não pode ser negativo.", "preco")
    centavos = int((dec * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    if centavos <= 0:
        raise ErroValidacao("O preço deve ser maior que zero.", "preco")
    if centavos > PRECO_MAXIMO_CENTAVOS:
        raise ErroValidacao("Preço acima do limite permitido (R$ 1.000.000,00).", "preco")
    return centavos


def texto_opcional(valor, maximo=500):
    if valor is None:
        return None
    if isinstance(valor, float) and valor.is_integer():
        valor = int(valor)
    texto = re.sub(r"\s+", " ", str(valor)).strip()
    if not texto:
        return None
    return texto[:maximo]


def validar_nome(valor) -> str:
    nome = texto_opcional(valor, 200)
    if not nome:
        raise ErroValidacao("Informe o nome do produto.", "nome")
    if len(nome) < 2:
        raise ErroValidacao("O nome do produto está muito curto.", "nome")
    return nome


def formatar_reais(centavos) -> str:
    if centavos is None:
        return ""
    negativo = centavos < 0
    c = abs(int(centavos))
    inteiro, cent = divmod(c, 100)
    s = f"{inteiro:,}".replace(",", ".") + f",{cent:02d}"
    return ("-R$ " if negativo else "R$ ") + s


def normalizar_cabecalho(texto) -> str:
    """'Código de Barras ' -> 'codigo de barras' (sem acentos, minúsculo)."""
    if texto is None:
        return ""
    t = unicodedata.normalize("NFKD", str(texto))
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = re.sub(r"\s+", " ", t.lower()).strip()
    return t
