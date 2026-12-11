"""Interpretação de valores isolados: números, datas, textos e marcadores de vazio."""

from __future__ import annotations

import math
import re
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime, time
from numbers import Number

VAZIOS = {"", "-", "--", "n/a", "na", "#n/a", "n/d", "nd", "null", "none", "nan", "nat", "?"}
ERROS_EXCEL = {"#ref!", "#div/0!", "#value!", "#name?", "#num!", "#null!", "#valor!", "#nome?"}

_MOEDA = re.compile(r"^(-?)\s*R\$\s*")
_INTEIRO = re.compile(r"^-?\d+$")
_BR = re.compile(r"^-?(\d{1,3}(\.\d{3})+(,\d+)?|\d+,\d+)$")
_US = re.compile(r"^-?(\d{1,3}(,\d{3})+(\.\d+)?|\d+\.\d+)$")
_DATA = re.compile(
    r"^(\d{1,4})([/\-.])(\d{1,2})\2(\d{1,4})(?:[ T](\d{1,2}):(\d{2})(?::(\d{2})(?:\.\d+)?)?)?$"
)


def normalizar(valor) -> str:
    """Forma de comparação: sem acentos, sem caixa e sem espaços extras."""
    texto = unicodedata.normalize("NFKD", str(valor))
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return " ".join(texto.casefold().split())


def limpar_espacos(texto: str) -> str:
    """Remove espaços nas pontas e repetidos, mantendo quebras de linha."""
    return "\n".join(" ".join(linha.split()) for linha in texto.strip().split("\n"))


def ausente(valor) -> bool:
    if valor is None or valor != valor:
        return True
    return isinstance(valor, str) and valor.strip().casefold() in VAZIOS


def erro_excel(valor) -> bool:
    return isinstance(valor, str) and valor.strip().casefold() in ERROS_EXCEL


@dataclass(frozen=True)
class Numero:
    valor: float
    # nativo, inteiro, br (1.234,56), us (1,234.56), ambiguo_br (1.234) ou ambiguo_us (1,234)
    formato: str
    moeda: bool = False


def ler_numero(valor) -> Numero | None:
    if isinstance(valor, bool):
        return None
    if isinstance(valor, Number):
        return Numero(float(valor), "nativo") if math.isfinite(valor) else None
    if not isinstance(valor, str):
        return None

    texto = valor.strip().replace(" ", " ").replace("−", "-")
    negativo_contabil = texto.startswith("(") and texto.endswith(")")
    if negativo_contabil:
        texto = texto[1:-1].strip()
    sem_moeda = _MOEDA.sub(r"\1", texto)
    moeda = sem_moeda != texto
    texto = sem_moeda

    if _INTEIRO.match(texto):
        formato, numero = "inteiro", float(texto)
    elif re.match(r"^-?[1-9]\d{0,2}\.\d{3}$", texto):
        formato, numero = "ambiguo_br", float(texto.replace(".", ""))
    elif re.match(r"^-?[1-9]\d{0,2},\d{3}$", texto):
        formato, numero = "ambiguo_us", float(texto.replace(",", "."))
    elif _BR.match(texto):
        formato, numero = "br", float(texto.replace(".", "").replace(",", "."))
    elif _US.match(texto):
        formato, numero = "us", float(texto.replace(",", ""))
    else:
        return None
    return Numero(-numero if negativo_contabil else numero, formato, moeda)


@dataclass(frozen=True)
class Data:
    valor: datetime | None  # None quando a data não existe no calendário
    formato: str
    motivo: str = ""


def ler_data(valor, mes_primeiro: bool = False) -> Data | None:
    """Data reconhecida, data impossível (valor None) ou None se não parece data."""
    if isinstance(valor, datetime):
        return _no_intervalo(valor, "nativo")
    if isinstance(valor, date):
        return _no_intervalo(datetime.combine(valor, time()), "nativo")
    if not isinstance(valor, str):
        return None
    partes = _DATA.match(valor.strip())
    if not partes:
        return None

    a, separador, b, c, *horario = partes.groups()
    if len(a) == 4 and len(c) <= 2:
        ano, mes, dia, formato = a, b, c, f"AAAA{separador}MM{separador}DD"
    elif len(a) <= 2 and len(c) in (2, 4):
        dia, mes = (b, a) if mes_primeiro else (a, b)
        ordem = ("MM", "DD") if mes_primeiro else ("DD", "MM")
        ano = c if len(c) == 4 else str(2000 + int(c) if int(c) < 50 else 1900 + int(c))
        formato = separador.join([*ordem, "A" * len(c)])
    else:
        return None
    try:
        return _no_intervalo(datetime(int(ano), int(mes), int(dia), *(int(h or 0) for h in horario)), formato)
    except ValueError:
        return Data(None, formato, "A data não existe no calendário.")


def _no_intervalo(valor: datetime, formato: str) -> Data:
    if not 1900 <= valor.year <= 2100:
        return Data(None, formato, f"O ano {valor.year} está fora do intervalo esperado.")
    return Data(valor, formato)


def mascara(texto: str) -> str:
    """Desenho de um código: HG-00123 vira AA-99999."""
    return "".join("9" if c.isdigit() else ("A" if c.isupper() else "a") if c.isalpha() else c
                   for c in texto)


def exibir(valor) -> str:
    """Valor como o usuário espera ler em português."""
    if valor is None or valor != valor:
        return ""
    if isinstance(valor, datetime):
        com_hora = valor.hour or valor.minute or valor.second
        return valor.strftime("%d/%m/%Y %H:%M" if com_hora else "%d/%m/%Y")
    if isinstance(valor, date):
        return valor.strftime("%d/%m/%Y")
    if isinstance(valor, bool):
        return "Verdadeiro" if valor else "Falso"
    if isinstance(valor, float):
        if valor.is_integer():
            return str(int(valor))
        return f"{valor:.10f}".rstrip("0").replace(".", ",")
    return str(valor)
