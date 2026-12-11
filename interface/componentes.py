"""Blocos visuais reutilizados pelas páginas."""

from __future__ import annotations

from html import escape
from pathlib import Path

import streamlit as st

_CSS = Path(__file__).with_name("tema.css")

# O Streamlit remove SVG embutido; o símbolo é desenhado em tema.css.
_MARCA = """
<div class="df-marca">
  <i aria-hidden="true"></i>
  <div><strong>DataFlow</strong><span>Análise e qualidade de dados</span></div>
</div>
"""


def aplicar_tema() -> None:
    st.html(_CSS)


def marca() -> None:
    st.html(_MARCA)


def arquivo_em_uso(nome: str, detalhe: str) -> None:
    st.html(f'<div class="df-em-uso">Base analisada<strong>{escape(nome)}</strong>{escape(detalhe)}</div>')


def titulo(texto: str, descricao: str = "") -> None:
    paragrafo = f"<p>{escape(descricao)}</p>" if descricao else ""
    st.html(f'<div class="df-titulo"><h1>{escape(texto)}</h1>{paragrafo}</div>')


def secao(texto: str, descricao: str = "") -> None:
    paragrafo = f"<p>{escape(descricao)}</p>" if descricao else ""
    st.html(f'<div class="df-secao"><h2>{escape(texto)}</h2>{paragrafo}</div>')


def painel(chave: str):
    """Superfície branca; a chave vira a classe usada no CSS."""
    return st.container(key=f"painel_{chave}")


def indicadores(itens: list[tuple[str, str, str]], medidor: float | None = None) -> None:
    """Cards (rótulo, valor, nota). ``medidor`` desenha a proporção no último card."""
    cards = []
    for i, (rotulo, valor, nota) in enumerate(itens):
        barra = ""
        if medidor is not None and i == len(itens) - 1:
            barra = f'<div class="df-medidor"><span style="width:{medidor * 100:.1f}%"></span></div>'
        cards.append(
            f'<div class="df-indicador"><div class="rotulo">{escape(rotulo)}</div>'
            f'<div class="valor">{escape(valor)}</div>{barra}<div class="nota">{escape(nota)}</div></div>'
        )
    classe = "df-indicadores tres" if len(itens) == 3 else "df-indicadores"
    st.html(f'<div class="{classe}">{"".join(cards)}</div>')


def registro(campos: list[tuple[str, str, bool]]) -> None:
    """Registro original; o terceiro item indica se o campo tem inconsistência."""
    partes = []
    for nome, valor, marcado in campos:
        vazio = not valor.strip()
        classes = " ".join(c for c, ativo in (("marcado", marcado), ("vazio", vazio)) if ativo)
        conteudo = "vazio" if vazio else escape(valor)
        partes.append(f'<div><dt>{escape(nome)}</dt><dd class="{classes}">{conteudo}</dd></div>')
    st.html(f'<dl class="df-registro">{"".join(partes)}</dl>')


def definicoes(itens: dict[str, str]) -> None:
    linhas = "".join(f"<dt>{escape(k)}</dt><dd>{escape(v)}</dd>" for k, v in itens.items())
    st.html(f'<dl class="df-tipos">{linhas}</dl>')
