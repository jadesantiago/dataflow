"""DataFlow: análise e qualidade de dados. Execute com: streamlit run app.py --server.address localhost"""

import streamlit as st

from interface import componentes as ui
from interface import estado
from interface.formato import plural
from interface.navegacao import PAGINAS

st.set_page_config(page_title="DataFlow", page_icon=":material/water_drop:", layout="wide")
ui.aplicar_tema()
pagina = st.navigation(PAGINAS, position="hidden")

with st.sidebar:
    ui.marca()
    for item in PAGINAS:
        st.page_link(item)
    if atual := estado.resultado():
        registros = plural(atual.total, "registro", "registros")
        ui.arquivo_em_uso(atual.base.nome, f"{atual.base.aba}, {registros}" if atual.base.aba else registros)

if aviso := st.session_state.pop("aviso", None):
    st.toast(aviso, icon=":material/check_circle:")

pagina.run()
