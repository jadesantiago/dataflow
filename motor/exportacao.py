"""Geração das planilhas para download."""

from __future__ import annotations

import io
from datetime import date, datetime, time, timedelta
from numbers import Number

import pandas as pd
from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from motor.analise import (
    COLUNAS_PROBLEMAS,
    EXPLICACOES,
    LINHA_INTEIRA,
    Resultado,
    resumo_por_coluna,
    resumo_por_tipo,
)
from motor.tratamento import BaseTratada
from motor.valores import ERROS_EXCEL, ausente

_TITULO = Font(name="Calibri", size=16, bold=True, color="172B3A")
_CABECALHO = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
_FUNDO_CABECALHO = PatternFill("solid", fgColor="172B3A")
_DESTAQUE = PatternFill("solid", fgColor="F3E7D3")
_LARGURA_MAXIMA = 60


def exportar_base_analisada(resultado: Resultado) -> bytes:
    """Valores originais, com a situação de cada registro e as células destacadas."""
    base, problemas = resultado.base, resultado.problemas
    tipos: dict[int, list[str]] = {}
    destaques: dict[int, set[str]] = {}
    for p, coluna, tipo in zip(problemas["posicao"], problemas["Coluna"], problemas["Tipo"]):
        if p >= 0:
            lista = tipos.setdefault(p, [])
            if tipo not in lista:
                lista.append(tipo)
            destaques.setdefault(p, set()).add(coluna)

    total = range(len(base.dados))
    saida = _com_controle(base.dados, {
        "Linha de origem": base.linhas,
        "Situação": ["Com inconsistência" if i in tipos else "Válido" for i in total],
        "Inconsistências": ["; ".join(tipos.get(i, [])) for i in total],
    })
    livro = Workbook(write_only=True)
    _aba_resumo(livro, resultado)
    _aba_tabela(livro, "Base analisada", saida, destaques)
    return _salvar(livro)


def exportar_inconsistencias(resultado: Resultado) -> bytes:
    livro = Workbook(write_only=True)
    _aba_tabela(livro, "Inconsistências", resultado.problemas[COLUNAS_PROBLEMAS])
    por_tipo = resumo_por_tipo(resultado.problemas)
    por_tipo["O que significa"] = por_tipo["Tipo"].map(EXPLICACOES)
    _aba_tabela(livro, "Por tipo", por_tipo)
    _aba_tabela(livro, "Por coluna", resumo_por_coluna(resultado.problemas))
    return _salvar(livro)


def exportar_base_tratada(resultado: Resultado, tratada: BaseTratada) -> bytes:
    livro = Workbook(write_only=True)
    _aba_tabela(livro, "Base tratada", _com_controle(tratada.dados, {
        "Linha de origem": tratada.linhas,
        "Pendências": tratada.pendencias,
    }))
    _aba_tabela(livro, "Alterações", tratada.alteracoes)
    if len(tratada.conversoes):
        _aba_tabela(livro, "Conversões", tratada.conversoes)
    if len(tratada.separados):
        _aba_tabela(livro, "Duplicados separados", _com_controle(
            tratada.separados, {"Linha de origem": tratada.linhas_separadas}))
    _aba_resumo(livro, resultado, [
        ("Células corrigidas", len(tratada.alteracoes)),
        ("Registros com pendências", tratada.com_pendencia),
        ("Registros duplicados separados em outra aba", len(tratada.separados)),
    ])
    return _salvar(livro)


def _com_controle(dados: pd.DataFrame, extras: dict[str, list]) -> pd.DataFrame:
    """Acrescenta colunas de controle sem colidir com as colunas do usuário."""
    saida = dados.copy()
    for nome, valores in extras.items():
        while nome in saida.columns:
            nome += " (DataFlow)"
        saida[nome] = pd.Series(valores, index=saida.index, dtype=object)
    return saida


def _aba_resumo(livro: Workbook, resultado: Resultado, extras=()) -> None:
    aba = livro.create_sheet("Resumo")
    aba.column_dimensions["A"].width = 46
    aba.column_dimensions["B"].width = 44
    aba.sheet_view.showGridLines = False
    aba.append([_celula(aba, "Resumo da análise", _TITULO)])
    aba.append([])
    itens = [
        ("Arquivo", resultado.base.nome),
        ("Planilha", resultado.base.aba or "Não se aplica (CSV)"),
        ("Data da análise", resultado.momento.replace(microsecond=0)),
        ("Registros analisados", resultado.total),
        ("Registros válidos", resultado.validos),
        ("Inconsistências encontradas", len(resultado.problemas)),
        ("Qualidade dos dados (registros válidos ÷ total)", resultado.qualidade),
        *extras,
    ]
    for rotulo, valor in itens:
        celula = _celula(aba, valor)
        celula.alignment = Alignment(horizontal="left")
        if isinstance(valor, float):
            celula.number_format = "0.0%"
        aba.append([_celula(aba, rotulo), celula])


def _aba_tabela(livro: Workbook, titulo: str, tabela: pd.DataFrame,
                destaques: dict[int, set[str]] | None = None) -> None:
    aba = livro.create_sheet(titulo)
    colunas = list(tabela.columns)
    for i, nome in enumerate(colunas, start=1):
        amostra = [str(v) for v in tabela[nome].head(200) if not ausente(v)]
        largura = max([len(str(nome)) + 4, *(len(v) + 2 for v in amostra)])
        aba.column_dimensions[get_column_letter(i)].width = min(largura, _LARGURA_MAXIMA)
    aba.freeze_panes = "A2"
    aba.auto_filter.ref = f"A1:{get_column_letter(len(colunas))}{len(tabela) + 1}"

    cabecalho = []
    for nome in colunas:
        celula = _celula(aba, nome, _CABECALHO)
        celula.fill = _FUNDO_CABECALHO
        cabecalho.append(celula)
    aba.append(cabecalho)

    destaques = destaques or {}
    for i, registro in enumerate(tabela.itertuples(index=False, name=None)):
        marcadas = destaques.get(i, ())
        linha = []
        for nome, valor in zip(colunas, registro):
            marcada = nome in marcadas or LINHA_INTEIRA in marcadas
            if not marcada and _dispensa_celula(valor):
                linha.append(_valor(valor))
                continue
            celula = _celula(aba, valor)
            if marcada:
                celula.fill = _DESTAQUE
            linha.append(celula)
        aba.append(linha)


def _valor(valor):
    """Valor aceito pelo Excel, sem caracteres de controle."""
    if valor is None or valor is pd.NA or valor != valor:
        return None
    if isinstance(valor, str):
        return ILLEGAL_CHARACTERS_RE.sub("", valor)
    if isinstance(valor, Number) and hasattr(valor, "item"):
        return valor.item()
    if isinstance(valor, (Number, datetime, date, time, timedelta)):
        return valor
    return str(valor)


def _celula(aba, valor, fonte: Font | None = None) -> WriteOnlyCell:
    valor = _valor(valor)
    celula = WriteOnlyCell(aba, value=valor)
    if isinstance(valor, str):
        celula.data_type = "s"  # um texto iniciado por "=" não pode virar fórmula
    elif isinstance(valor, datetime):
        tem_hora = valor.hour or valor.minute or valor.second
        celula.number_format = "dd/mm/yyyy hh:mm" if tem_hora else "dd/mm/yyyy"
    elif isinstance(valor, date):
        celula.number_format = "dd/mm/yyyy"
    if fonte:
        celula.font = fonte
    return celula


def _dispensa_celula(valor) -> bool:
    """Textos comuns e números vão direto para a planilha, o que é bem mais rápido."""
    if isinstance(valor, str):
        return not valor.startswith("=") and valor.casefold() not in ERROS_EXCEL
    return isinstance(valor, (int, float))


def _salvar(livro: Workbook) -> bytes:
    memoria = io.BytesIO()
    livro.save(memoria)
    return memoria.getvalue()
