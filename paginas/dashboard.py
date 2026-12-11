import pandas as pd
import streamlit as st

from interface import componentes as ui
from interface import graficos
from interface.formato import inteiro, percentual, plural
from interface.navegacao import RESULTADOS, exigir_resultado
from motor.analise import resumo_por_coluna, resumo_por_tipo

resultado = exigir_resultado("Dashboard")
problemas = resultado.problemas
afetados = resultado.total - resultado.validos

ui.titulo("Dashboard", f"{resultado.base.rotulo}, analisado em {resultado.momento:%d/%m/%Y às %H:%M}.")
ui.indicadores(
    [
        ("Registros analisados", inteiro(resultado.total),
         f"em {plural(len(resultado.perfil), 'coluna', 'colunas')}"),
        ("Registros válidos", inteiro(resultado.validos), "sem nenhuma inconsistência"),
        ("Inconsistências", inteiro(len(problemas)),
         f"em {plural(afetados, 'registro', 'registros')}"),
        ("Qualidade dos dados", percentual(resultado.qualidade), "registros válidos ÷ analisados"),
    ],
    medidor=resultado.qualidade,
)

if problemas.empty:
    st.success("Nenhuma inconsistência foi encontrada com as regras utilizadas.",
               icon=":material/check_circle:")
else:
    esquerda, direita = st.columns(2, gap="medium")
    with esquerda, ui.painel("tipos"):
        ui.secao("Problemas por tipo", "Quantidade de inconsistências em cada categoria.")
        graficos.barras(resumo_por_tipo(problemas), "grafico_tipos", "Inconsistências por tipo")
    with direita, ui.painel("colunas"):
        ui.secao("Problemas por coluna", "As seis colunas com mais inconsistências.")
        graficos.barras(resumo_por_coluna(problemas).head(6), "grafico_colunas", "Inconsistências por coluna")

with ui.painel("perfil"):
    ui.secao("Colunas da base", "O tipo é identificado pelo conteúdo predominante em cada coluna.")
    contagem = problemas["Coluna"].value_counts()
    st.dataframe(
        pd.DataFrame([
            {
                "Coluna": c.nome,
                "Tipo identificado": c.tipo,
                "Preenchimento": percentual(c.preenchimento),
                "Inconsistências": int(contagem.get(c.nome, 0)),
            }
            for c in resultado.perfil.values()
        ]),
        hide_index=True,
        column_config={
            "Coluna": st.column_config.TextColumn(width="large"),
            "Preenchimento": st.column_config.TextColumn(help="Parcela dos registros com valor nesta coluna"),
        },
    )
    if not problemas.empty:
        st.page_link(RESULTADOS, label="Ver cada inconsistência", icon=":material/arrow_forward:")
