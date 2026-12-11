"""Descoberta do que cada coluna contém e dos padrões que ela segue."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime

import pandas as pd

from motor.valores import (
    ausente,
    erro_excel,
    exibir,
    ler_data,
    ler_numero,
    limpar_espacos,
    mascara,
    normalizar,
)

NUMERO, DATA, TEXTO, CODIGO, MISTO, VAZIA = "Número", "Data", "Texto", "Código", "Misto", "Vazia"

MAIORIA = 0.6  # parcela mínima para definir o tipo da coluna
PADRAO_CODIGO = 0.8  # parcela mínima para considerar que existe um padrão de código
MAX_CATEGORIAS = 50

_PALAVRAS_CODIGO = {
    "codigo", "cod", "id", "matricula", "cpf", "cnpj", "cep", "rg", "telefone",
    "celular", "protocolo", "chave", "sku", "ean",
}
_PALAVRAS_POSITIVAS = {
    "valor", "fatura", "preco", "consumo", "quantidade", "qtd", "qtde", "total", "custo",
    "receita", "faturamento", "salario", "idade", "estoque", "volume", "peso", "pagamento",
}
_PALAVRAS_COM_SINAL = {
    "saldo", "variacao", "ajuste", "estorno", "diferenca", "desconto", "resultado", "lucro",
    "margem", "credito", "temperatura",
}


def palavras(nome: str) -> set[str]:
    return set("".join(c if c.isalnum() else " " for c in normalizar(nome)).split())


@dataclass
class Coluna:
    nome: str
    tipo: str
    total: int
    preenchidos: int
    # Código
    padrao: str | None = None
    # Texto: forma normalizada -> grafia predominante, quando a coluna é uma categoria
    categorias: dict[str, str] = field(default_factory=dict)
    so_texto: bool = False
    # Número
    nativos: bool = False
    decimal_us: bool = False
    numeros_ambiguos: bool = False
    usa_moeda: bool = False
    # Data
    mes_primeiro: bool = False
    ordem_ambigua: bool = False
    formato_data: str | None = None

    @property
    def preenchimento(self) -> float:
        return self.preenchidos / self.total if self.total else 0.0

    def numero(self, valor) -> float | None:
        """Valor numérico segundo a convenção da coluna; None se ilegível ou ambíguo."""
        lido = ler_numero(valor)
        if lido is None:
            return None
        if not lido.formato.startswith("ambiguo"):
            return lido.valor
        if self.numeros_ambiguos:
            return None
        if lido.formato == "ambiguo_br" and self.decimal_us:
            return lido.valor / 1000
        if lido.formato == "ambiguo_us" and self.decimal_us:
            return lido.valor * 1000
        return lido.valor

    def corrigir(self, valor):
        """Correção segura do valor, ou o próprio valor quando não há uma única leitura."""
        if ausente(valor) or erro_excel(valor):
            return valor
        if self.tipo == NUMERO and isinstance(valor, str):
            numero = self.numero(valor)
            if numero is None:
                return valor
            numero = round(numero, 10)
            return int(numero) if numero.is_integer() else numero
        if self.tipo == DATA and isinstance(valor, str):
            data = ler_data(valor, self.mes_primeiro)
            if data is None or data.valor is None or (
                self.ordem_ambigua and _troca_possivel(valor)
            ):
                return valor
            return data.valor
        if self.tipo == CODIGO and self.padrao:
            return _ajustar_ao_padrao(valor, self.padrao)
        if isinstance(valor, str) and self.tipo in (TEXTO, CODIGO, MISTO):
            limpo = limpar_espacos(valor)
            return self.categorias.get(normalizar(limpo), limpo)
        return valor


def perfilar(dados: pd.DataFrame) -> dict[str, Coluna]:
    return {nome: _perfilar_coluna(nome, dados[nome].tolist()) for nome in dados.columns}


def sugerir_opcionais(perfil: dict[str, Coluna]) -> list[str]:
    """Colunas vazias em mais da metade dos registros provavelmente são opcionais."""
    return [c.nome for c in perfil.values() if c.preenchimento < 0.5]


def sugerir_nao_negativas(perfil: dict[str, Coluna]) -> list[str]:
    return [
        c.nome for c in perfil.values()
        if c.tipo == NUMERO
        and palavras(c.nome) & _PALAVRAS_POSITIVAS
        and not palavras(c.nome) & _PALAVRAS_COM_SINAL
    ]


def sugerir_chave(dados: pd.DataFrame, perfil: dict[str, Coluna]) -> str | None:
    """Primeiro código que quase nunca se repete; um código recorrente não é chave."""
    for coluna in perfil.values():
        if coluna.tipo == CODIGO and coluna.preenchidos:
            valores = [normalizar(exibir(v)) for v in dados[coluna.nome] if not ausente(v)]
            if len(set(valores)) / len(valores) >= 0.9:
                return coluna.nome
    return None


def _perfilar_coluna(nome: str, valores: list) -> Coluna:
    preenchidos = [v for v in valores if not ausente(v)]
    coluna = Coluna(nome, VAZIA, len(valores), len(preenchidos))
    uteis = [v for v in preenchidos if not erro_excel(v)]
    if not uteis:
        return coluna

    contagem = Counter(uteis_texto := [exibir(v).strip() for v in uteis])
    if _parece_codigo(nome, uteis, uteis_texto):
        coluna.tipo = CODIGO
        coluna.padrao = _padrao_dominante(contagem)
        return coluna

    datas = [v for v in uteis if ler_data(v) is not None]
    numeros = [v for v in uteis if ler_numero(v) is not None]
    quantidade = len(uteis)
    textos = quantidade - len(datas) - len(numeros)

    if len(datas) / quantidade >= MAIORIA:
        coluna.tipo = DATA
        _detalhar_datas(coluna, datas)
    elif len(numeros) / quantidade >= MAIORIA:
        coluna.tipo = NUMERO
        _detalhar_numeros(coluna, numeros)
    elif textos / quantidade >= MAIORIA:
        coluna.tipo = TEXTO
        coluna.so_texto = textos / quantidade >= 0.9
        coluna.categorias = _categorias(uteis)
        padrao = _padrao_dominante(contagem)
        if padrao and "9" in padrao and not coluna.categorias:
            coluna.tipo, coluna.padrao = CODIGO, padrao
    else:
        coluna.tipo = MISTO
    return coluna


def _parece_codigo(nome: str, valores: list, textos: list[str]) -> bool:
    if palavras(nome) & _PALAVRAS_CODIGO:
        # "Data do protocolo" ou "Valor por ID" continuam sendo data e número.
        return not palavras(nome) & {"data", "valor", "total", "quantidade", "qtd"}
    # Zeros à esquerda e números muito longos se perdem ao virar número.
    return any(
        isinstance(v, str) and t.isdigit() and ((len(t) > 1 and t[0] == "0") or len(t) > 15)
        for v, t in zip(valores, textos)
    )


def _padrao_dominante(contagem: Counter) -> str | None:
    mascaras: Counter = Counter()
    for texto, vezes in contagem.items():
        mascaras[mascara(texto)] += vezes
    total = sum(mascaras.values())
    if set("".join(mascaras)) == {"9"}:
        return None  # sequência numérica comum: 1, 2, ... 1000
    padrao, vezes = mascaras.most_common(1)[0]
    return padrao if total >= 5 and vezes / total >= PADRAO_CODIGO else None


def _ajustar_ao_padrao(valor, padrao: str):
    """Recoloca caixa e separadores; nunca inventa ou remove letras e dígitos."""
    texto = exibir(valor).strip()
    if mascara(texto) == padrao:
        return texto if isinstance(valor, str) else valor
    caracteres = [c for c in texto if c.isalnum()]
    posicoes = [p for p in padrao if p in "9Aa"]
    if len(caracteres) != len(posicoes):
        return valor
    for c, p in zip(caracteres, posicoes):
        if (p == "9") != c.isdigit():
            return valor
    fila = iter(caracteres)
    return "".join(
        (next(fila).upper() if p == "A" else next(fila).lower() if p == "a" else next(fila))
        if p in "9Aa" else p
        for p in padrao
    )


def _categorias(valores: list) -> dict[str, str]:
    grupos: dict[str, Counter] = {}
    for valor in valores:
        if isinstance(valor, str):
            limpo = limpar_espacos(valor)
            grupos.setdefault(normalizar(limpo), Counter())[limpo] += 1
    if not grupos or len(grupos) > min(MAX_CATEGORIAS, 0.2 * len(valores)):
        return {}
    return {
        chave: max(grafias, key=lambda g: (grafias[g], not g.isupper() and not g.islower()))
        for chave, grafias in grupos.items()
    }


def _detalhar_numeros(coluna: Coluna, valores: list) -> None:
    lidos = [ler_numero(v) for v in valores]
    formatos = Counter(n.formato for n in lidos)
    br, us = formatos["br"], formatos["us"]
    coluna.nativos = formatos["nativo"] >= len(lidos) / 2
    coluna.decimal_us = us > br
    coluna.numeros_ambiguos = bool(br and us) or (coluna.nativos and not br and not us)
    coluna.usa_moeda = sum(n.moeda for n in lidos) >= len(lidos) / 2


def _detalhar_datas(coluna: Coluna, valores: list) -> None:
    so_dia, so_mes = 0, 0
    for valor in valores:
        if isinstance(valor, str):
            dia_antes = ler_data(valor).valor is not None
            mes_antes = ler_data(valor, mes_primeiro=True).valor is not None
            so_dia += dia_antes and not mes_antes
            so_mes += mes_antes and not dia_antes
    coluna.mes_primeiro = so_mes > so_dia
    coluna.ordem_ambigua = min(so_dia, so_mes) >= max(1, 0.1 * len(valores))
    formatos = Counter(ler_data(v, coluna.mes_primeiro).formato for v in valores)
    coluna.formato_data = formatos.most_common(1)[0][0]


def _troca_possivel(valor: str) -> bool:
    a, b = ler_data(valor), ler_data(valor, mes_primeiro=True)
    return isinstance(a.valor, datetime) and isinstance(b.valor, datetime) and a.valor != b.valor
