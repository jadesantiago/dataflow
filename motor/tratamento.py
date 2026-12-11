"""Versão tratada da base: só correções com uma única leitura possível.

Valores ausentes, datas inválidas, negativos e tipos inconsistentes permanecem
como estão e são listados como pendências. Nenhuma linha é descartada.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from motor import perfil as pf
from motor.analise import DUPLICADO, FORMATACAO, LINHA_INTEIRA, Resultado
from motor.valores import exibir

COLUNAS_ALTERACOES = ["Linha", "Coluna", "Valor original", "Valor tratado", "Motivo"]


@dataclass
class BaseTratada:
    dados: pd.DataFrame
    linhas: list[int]
    pendencias: list[str]
    separados: pd.DataFrame  # duplicados idênticos, quando o usuário pede a separação
    linhas_separadas: list[int]
    alteracoes: pd.DataFrame
    conversoes: pd.DataFrame

    @property
    def com_pendencia(self) -> int:
        return sum(bool(p) for p in self.pendencias)


def tratar(resultado: Resultado, separar_duplicados: bool = False) -> BaseTratada:
    base, problemas = resultado.base, resultado.problemas
    formatacao = problemas[(problemas["Tipo"] == FORMATACAO) & (problemas["posicao"] >= 0)]
    motivos = {
        (p, c): d for p, c, d in
        zip(formatacao["posicao"], formatacao["Coluna"], formatacao["Descrição"])
    }

    tratados: dict[str, list] = {}
    alteracoes, conversoes, resolvidos = [], [], set()
    for nome, coluna in resultado.perfil.items():
        novos, convertidos = [], 0
        for i, valor in enumerate(base.dados[nome].tolist()):
            novo = coluna.corrigir(valor)
            novos.append(novo)
            if type(novo) is type(valor) and (novo is valor or novo == valor or novo != novo):
                continue
            if (i, nome) in motivos:
                resolvidos.add((i, nome))
                alteracoes.append((base.linhas[i], nome, exibir(valor), exibir(novo), motivos[i, nome]))
            else:
                convertidos += 1
        tratados[nome] = novos
        if convertidos:
            destino = {pf.NUMERO: "número", pf.DATA: "data"}.get(coluna.tipo, "texto padronizado")
            conversoes.append((nome, convertidos, f"Texto convertido em {destino}, sem mudar o valor"))

    pendencias: dict[int, list[str]] = {}
    for p, nome, tipo in zip(problemas["posicao"], problemas["Coluna"], problemas["Tipo"]):
        if p >= 0 and not (tipo == FORMATACAO and (p, nome) in resolvidos):
            pendencias.setdefault(p, []).append(
                tipo if nome == LINHA_INTEIRA else f"{nome}: {tipo.lower()}"
            )

    separar = set()
    if separar_duplicados:
        identicos = (problemas["Tipo"] == DUPLICADO) & (problemas["Coluna"] == LINHA_INTEIRA)
        separar = set(problemas.loc[identicos, "posicao"])
    dados = pd.DataFrame(tratados, columns=base.dados.columns, dtype=object)
    ficam = [i for i in range(len(dados)) if i not in separar]
    saem = sorted(separar)
    return BaseTratada(
        dados=dados.iloc[ficam].reset_index(drop=True),
        linhas=[base.linhas[i] for i in ficam],
        pendencias=["; ".join(pendencias.get(i, [])) for i in ficam],
        separados=dados.iloc[saem].reset_index(drop=True),
        linhas_separadas=[base.linhas[i] for i in saem],
        alteracoes=pd.DataFrame(alteracoes, columns=COLUNAS_ALTERACOES)
        .sort_values("Linha", kind="stable", ignore_index=True),
        conversoes=pd.DataFrame(conversoes, columns=["Coluna", "Células", "Conversão"]),
    )
