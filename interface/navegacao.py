"""Páginas do aplicativo e ações compartilhadas entre elas."""

import streamlit as st

from interface import componentes as ui
from interface import estado
from motor.leitura import ErroLeitura

DASHBOARD = st.Page("paginas/dashboard.py", title="Dashboard", icon=":material/space_dashboard:", default=True)
IMPORTACAO = st.Page("paginas/importacao.py", title="Importação", icon=":material/upload_file:")
RESULTADOS = st.Page("paginas/resultados.py", title="Resultados", icon=":material/fact_check:")
EXPORTACAO = st.Page("paginas/exportacao.py", title="Exportação", icon=":material/download:")
PAGINAS = [DASHBOARD, IMPORTACAO, RESULTADOS, EXPORTACAO]


def botao_demonstracao(chave: str) -> None:
    if not st.button("Carregar dados de demonstração", key=chave, icon=":material/water_drop:"):
        return
    try:
        with st.spinner("Lendo e analisando a base da HidroGestão…"):
            estado.carregar_demonstracao()
    except (ErroLeitura, OSError):
        st.error("A base de demonstração não foi encontrada. Gere-a com: python scripts/gerar_demo.py")
        return
    st.session_state.aviso = "Base de demonstração carregada e analisada."
    st.switch_page(DASHBOARD)


def exigir_resultado(nome_pagina: str):
    """Resultado atual, ou um estado vazio que mostra o próximo passo."""
    if atual := estado.resultado():
        return atual
    ui.titulo(nome_pagina)
    with ui.painel("vazio"):
        if estado.base():
            ui.secao("A base foi carregada, mas ainda não foi analisada",
                     "Confira a prévia e as regras na página de importação e execute a análise.")
            st.page_link(IMPORTACAO, label="Ir para a importação", icon=":material/arrow_forward:")
        else:
            ui.secao("Nenhuma base analisada ainda",
                     "Envie uma planilha Excel ou CSV para localizar valores ausentes, duplicidades, "
                     "datas inválidas e outros problemas. Para conhecer o sistema, use a base fictícia "
                     "da HidroGestão, uma empresa de saneamento.")
            with st.container(horizontal=True):
                if st.button("Importar arquivo", type="primary", icon=":material/upload_file:"):
                    st.switch_page(IMPORTACAO)
                botao_demonstracao("demo_vazio")
    st.stop()
