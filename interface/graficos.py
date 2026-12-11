"""Gráficos Plotly no padrão visual do DataFlow."""

from __future__ import annotations

from html import escape

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from interface.formato import inteiro

PETROLEO, NAVY, TEXTO, APOIO, GRADE = "#244B49", "#172B3A", "#202B33", "#56626A", "#E8EBE7"
_FONTE = "Inter, 'Segoe UI', sans-serif"


def _estilo(figura: go.Figure, altura: int) -> go.Figure:
    figura.update_layout(
        height=altura, margin=dict(l=0, r=0, t=4, b=0), showlegend=False,
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family=_FONTE, size=13, color=TEXTO), separators=",.",
        hoverlabel=dict(bgcolor=NAVY, bordercolor=NAVY, font=dict(family=_FONTE, color="#FFF", size=13)),
        dragmode=False,
    )
    return figura


def _mostrar(figura: go.Figure, chave: str, descricao: str) -> None:
    st.plotly_chart(figura, theme=None, key=chave, alt=descricao, config={"displayModeBar": False})


def barras(tabela: pd.DataFrame, chave: str, descricao: str) -> None:
    """Barras horizontais; primeira coluna é o rótulo, segunda a quantidade."""
    rotulos, valores = tabela.iloc[:, 0].astype(str).tolist(), tabela.iloc[:, 1].tolist()
    curtos = [escape(r if len(r) <= 28 else r[:27] + "…") for r in rotulos]
    figura = go.Figure(go.Bar(
        x=valores, y=list(range(len(valores))), orientation="h", width=0.56,
        marker=dict(color=PETROLEO, cornerradius=3),
        text=[inteiro(v) for v in valores], textposition="outside", cliponaxis=False,
        textfont=dict(color=TEXTO), customdata=[[escape(r)] for r in rotulos],
        hovertemplate="%{customdata[0]}: %{text}<extra></extra>",
    ))
    _estilo(figura, 40 * len(valores) + 12)
    figura.update_xaxes(visible=False, fixedrange=True, range=[0, max(valores) * 1.3])
    figura.update_yaxes(
        range=[len(valores) - 0.5, -0.5], tickvals=list(range(len(curtos))), ticktext=curtos,
        ticklabelstandoff=10, showgrid=False, zeroline=False, fixedrange=True, automargin=True,
    )
    _mostrar(figura, chave, descricao)


def concentracao(linhas: pd.Series, primeira: int, ultima: int, chave: str) -> None:
    """Quantas inconsistências existem em cada trecho do arquivo."""
    extensao = ultima - primeira + 1
    tamanho = -(-extensao // 40)  # no máximo 40 trechos
    contagem = ((linhas.astype(int) - primeira) // tamanho).value_counts()
    inicios = list(range(primeira, ultima + 1, tamanho))
    fins = [min(i + tamanho - 1, ultima) for i in inicios]
    figura = go.Figure(go.Bar(
        x=[(i + f) / 2 for i, f in zip(inicios, fins)],
        y=[int(contagem.get(p, 0)) for p in range(len(inicios))],
        width=tamanho * 0.82, marker=dict(color=PETROLEO, cornerradius=2),
        customdata=[[inteiro(i), inteiro(f)] for i, f in zip(inicios, fins)],
        hovertemplate="Linhas %{customdata[0]} a %{customdata[1]}<br>Inconsistências: %{y}<extra></extra>",
    ))
    _estilo(figura, 190)
    eixo = dict(fixedrange=True, tickfont=dict(color=APOIO, size=12), zeroline=False, tickformat=",d",
                automargin=True)
    figura.update_xaxes(title=dict(text="Linha do arquivo", font=dict(size=12, color=APOIO), standoff=12),
                        showgrid=False, nticks=8, **eixo)
    figura.update_yaxes(gridcolor=GRADE, nticks=4, ticklabelstandoff=8, rangemode="tozero", **eixo)
    _mostrar(figura, chave, "Quantidade de inconsistências em cada trecho do arquivo")
