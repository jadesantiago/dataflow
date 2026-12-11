"""Identificação de inconsistências. A base original nunca é modificada."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd

from motor import perfil as pf
from motor.leitura import Base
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

AUSENTE = "Valor ausente"
DUPLICADO = "Registro duplicado"
DATA_INVALIDA = "Data inválida"
NEGATIVO = "Valor negativo indevido"
FORMATACAO = "Problema de formatação"
TIPO = "Tipo de dado inconsistente"

EXPLICACOES = {
    AUSENTE: "Célula vazia, ou preenchida com marcadores como N/A, em uma coluna obrigatória.",
    DUPLICADO: "Linha idêntica a outra, ou código que deveria ser único e se repete.",
    DATA_INVALIDA: "Data que não existe no calendário, fora do intervalo ou no futuro quando não deveria.",
    NEGATIVO: "Número menor que zero em uma coluna que só admite valores positivos.",
    FORMATACAO: "Valor legível, mas escrito fora do padrão: espaços, grafia, código, data ou número.",
    TIPO: "Conteúdo de natureza diferente do restante da coluna, como texto em coluna numérica.",
}
TIPOS = tuple(EXPLICACOES)

FUSO = ZoneInfo("America/Sao_Paulo")  # o servidor de hospedagem usa outro fuso
LINHA_INTEIRA = "Linha inteira"
COLUNAS_PROBLEMAS = ["Linha", "Coluna", "Tipo", "Valor encontrado", "Descrição", "Sugestão"]

_DATAS_PASSADAS = {"cadastro", "nascimento", "admissao", "abertura"}


@dataclass
class Regras:
    """O que o usuário confirmou sobre a base."""

    opcionais: list[str] = field(default_factory=list)
    nao_negativas: list[str] = field(default_factory=list)
    chave: str | None = None


@dataclass
class Resultado:
    base: Base
    perfil: dict[str, pf.Coluna]
    regras: Regras
    problemas: pd.DataFrame  # COLUNAS_PROBLEMAS + "posicao" (índice do registro ou -1)
    momento: datetime

    @property
    def total(self) -> int:
        return len(self.base.dados)

    @property
    def posicoes_com_problema(self) -> set[int]:
        return set(self.problemas["posicao"]) - {-1}

    @property
    def validos(self) -> int:
        return self.total - len(self.posicoes_com_problema)

    @property
    def qualidade(self) -> float:
        """Parcela de registros sem nenhuma inconsistência."""
        return self.validos / self.total if self.total else 0.0


def sugerir_regras(dados: pd.DataFrame, perfil: dict[str, pf.Coluna]) -> Regras:
    return Regras(
        opcionais=pf.sugerir_opcionais(perfil),
        nao_negativas=pf.sugerir_nao_negativas(perfil),
        chave=pf.sugerir_chave(dados, perfil),
    )


def analisar(base: Base, regras: Regras | None = None, agora: datetime | None = None) -> Resultado:
    agora = agora or datetime.now(FUSO).replace(tzinfo=None)
    perfil = pf.perfilar(base.dados)
    regras = regras or sugerir_regras(base.dados, perfil)
    coletor = _Coletor(base)

    linhas = list(base.dados.itertuples(index=False, name=None))
    em_branco = {i for i, valores in enumerate(linhas) if all(ausente(v) for v in valores)}
    for i in em_branco:
        coletor.registrar(i, LINHA_INTEIRA, AUSENTE, None, "A linha está em branco.",
                          "Confirme se o registro deveria existir.")

    for coluna in perfil.values():
        _verificar_coluna(base, coluna, regras, em_branco, agora, coletor)
    _verificar_duplicidades(base, linhas, perfil, regras, em_branco, coletor)
    return Resultado(base, perfil, regras, coletor.tabela(), agora)


class _Coletor:
    def __init__(self, base: Base):
        self._linhas = base.linhas
        self._itens: list[tuple] = []

    def registrar(self, posicao, coluna, tipo, valor, descricao, sugestao) -> None:
        linha = self._linhas[posicao] if posicao >= 0 else None
        self._itens.append((linha, coluna, tipo, exibir(valor), descricao, sugestao, posicao))

    def tabela(self) -> pd.DataFrame:
        tabela = pd.DataFrame(self._itens, columns=[*COLUNAS_PROBLEMAS, "posicao"])
        tabela["Linha"] = tabela["Linha"].astype("Int64")
        tabela["posicao"] = tabela["posicao"].astype("int64")
        return tabela.sort_values("posicao", kind="stable", ignore_index=True)


def _verificar_coluna(base, coluna, regras, em_branco, agora, coletor) -> None:
    obrigatoria = coluna.nome not in regras.opcionais
    sem_negativos = coluna.nome in regras.nao_negativas
    so_passado = bool(pf.palavras(coluna.nome) & _DATAS_PASSADAS)

    if coluna.tipo == pf.MISTO:
        coletor.registrar(-1, coluna.nome, TIPO, None,
                          "A coluna mistura números, datas e textos sem um tipo predominante.",
                          "Separe as informações em colunas diferentes ou padronize o preenchimento.")
    if coluna.ordem_ambigua:
        coletor.registrar(-1, coluna.nome, FORMATACAO, None,
                          "A coluna mistura datas dia/mês e mês/dia.",
                          "Confirme a ordem usada por cada origem; as datas ambíguas não serão convertidas.")

    memoria: dict = {}
    for i, valor in enumerate(base.dados[coluna.nome].tolist()):
        if i in em_branco:
            continue
        if ausente(valor):
            if obrigatoria:
                coletor.registrar(i, coluna.nome, AUSENTE, valor, "O campo está sem informação.",
                                  "Complete com a informação da origem.")
            continue
        chave = (type(valor), valor)
        if chave not in memoria:
            memoria[chave] = _verificar_valor(valor, coluna, sem_negativos, so_passado, agora)
        for tipo, descricao, sugestao in memoria[chave]:
            coletor.registrar(i, coluna.nome, tipo, valor, descricao, sugestao)


def _verificar_valor(valor, coluna, sem_negativos, so_passado, agora) -> list[tuple[str, str, str]]:
    if erro_excel(valor):
        return [(FORMATACAO, "A célula contém um erro de fórmula do Excel.",
                 "Corrija a fórmula na planilha de origem.")]
    if coluna.tipo == pf.NUMERO:
        return _verificar_numero(valor, coluna, sem_negativos)
    if coluna.tipo == pf.DATA:
        return _verificar_data(valor, coluna, so_passado, agora)
    if coluna.tipo == pf.CODIGO:
        return _verificar_codigo(valor, coluna)
    return _verificar_texto(valor, coluna)


def _verificar_numero(valor, coluna, sem_negativos):
    lido = ler_numero(valor)
    if lido is None:
        return [(TIPO, "A coluna é numérica, mas a célula contém outro tipo de conteúdo.",
                 "Substitua pelo número correto.")]
    achados = []
    numero = coluna.numero(valor)
    if sem_negativos and (lido.valor if numero is None else numero) < 0:
        achados.append((NEGATIVO, "O valor é negativo em uma coluna que não admite negativos.",
                        "Verifique se é um erro de sinal ou um estorno registrado no lugar errado."))
    if not isinstance(valor, str):
        return achados

    if numero is None:
        achados.append((FORMATACAO, "O separador pode indicar milhar ou decimal.",
                        "Confirme o valor na origem; ele não será convertido."))
        return achados
    if coluna.nativos:
        descricao = "O número está gravado como texto e fica fora de somas e filtros."
    elif lido.moeda and not coluna.usa_moeda:
        descricao = "O valor traz o símbolo da moeda, diferente do restante da coluna."
    elif lido.formato in ("br", "us") and (lido.formato == "us") != coluna.decimal_us:
        descricao = "O separador decimal é diferente do usado na coluna."
    else:
        return achados
    achados.append((FORMATACAO, descricao, f"Usar {exibir(coluna.corrigir(valor))}"))
    return achados


def _verificar_data(valor, coluna, so_passado, agora):
    lida = ler_data(valor, coluna.mes_primeiro)
    if lida is None:
        return [(TIPO, "A coluna é de datas, mas a célula contém outro tipo de conteúdo.",
                 "Substitua pela data correta.")]
    if lida.valor is None:
        return [(DATA_INVALIDA, lida.motivo, "Confirme a data correta na origem.")]
    if so_passado and lida.valor > agora:
        return [(DATA_INVALIDA, "A data está no futuro.", "Confirme a data correta na origem.")]
    if lida.formato == coluna.formato_data:
        return []
    corrigida = coluna.corrigir(valor)
    if corrigida is valor:
        return []
    descricao = (
        "A data está gravada como texto." if coluna.formato_data == "nativo"
        else f"A data está em {lida.formato}; a coluna usa {_nome_formato(coluna.formato_data)}."
    )
    return [(FORMATACAO, descricao, f"Usar {exibir(corrigida)}")]


def _nome_formato(formato: str) -> str:
    return "datas do Excel" if formato == "nativo" else formato


def _verificar_codigo(valor, coluna):
    texto = exibir(valor)
    if coluna.padrao:
        if mascara(texto) == coluna.padrao:
            return []
        corrigido = coluna.corrigir(valor)
        if corrigido != valor:
            return [(FORMATACAO, f"O código foge do padrão {coluna.padrao} (9 = dígito, A = letra).",
                     f"Usar {exibir(corrigido)}")]
        return [(FORMATACAO, f"O código foge do padrão {coluna.padrao} (9 = dígito, A = letra).",
                 "Confirme o código na origem.")]
    if texto != limpar_espacos(texto):
        return [(FORMATACAO, "Há espaços extras no código.", f"Usar {limpar_espacos(texto)}")]
    return []


def _verificar_texto(valor, coluna):
    if coluna.so_texto and (ler_numero(valor) or ler_data(valor)):
        return [(TIPO, "A coluna é de textos, mas a célula contém um número ou uma data.",
                 "Verifique se a informação foi digitada na coluna errada.")]
    if not isinstance(valor, str):
        return []
    limpo, corrigido = limpar_espacos(valor), coluna.corrigir(valor)
    if corrigido == valor:
        return []
    if corrigido == limpo:
        descricao = "Há espaços extras no início, no fim ou no meio do texto."
    else:
        descricao = "A grafia é diferente da usada no restante da coluna."
    return [(FORMATACAO, descricao, f"Usar {corrigido}")]


def _verificar_duplicidades(base, linhas, perfil, regras, em_branco, coletor) -> None:
    colunas = list(perfil.values())
    comparaveis = [
        [normalizar(exibir(coluna.corrigir(v))) for v in base.dados[coluna.nome]]
        for coluna in colunas
    ]
    posicao_chave = next((i for i, c in enumerate(colunas) if c.nome == regras.chave), None)
    vistas: dict[tuple, int] = {}
    chaves: dict[str, int] = {}

    for i, registro in enumerate(zip(*comparaveis)):
        if i in em_branco:
            continue
        if registro in vistas:
            coletor.registrar(i, LINHA_INTEIRA, DUPLICADO, None,
                              f"O registro repete a linha {base.linhas[vistas[registro]]}.",
                              "Mantenha apenas um dos registros, se a repetição for indevida.")
            continue
        vistas[registro] = i
        if posicao_chave is None or ausente(linhas[i][posicao_chave]):
            continue
        codigo = registro[posicao_chave]
        if codigo in chaves:
            coletor.registrar(i, regras.chave, DUPLICADO, linhas[i][posicao_chave],
                              f"O código já aparece na linha {base.linhas[chaves[codigo]]}, "
                              "com outras informações.",
                              "Compare os dois registros e defina qual está correto.")
        else:
            chaves[codigo] = i


def resumo_por_tipo(problemas: pd.DataFrame) -> pd.DataFrame:
    contagem = Counter(problemas["Tipo"])
    return pd.DataFrame(
        [(t, contagem[t]) for t in sorted(TIPOS, key=lambda t: -contagem[t])],
        columns=["Tipo", "Inconsistências"],
    )


def resumo_por_coluna(problemas: pd.DataFrame) -> pd.DataFrame:
    contagem = problemas["Coluna"].value_counts()
    return pd.DataFrame({"Coluna": contagem.index, "Inconsistências": contagem.to_numpy()})
