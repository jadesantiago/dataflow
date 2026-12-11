from pathlib import PurePath

import streamlit as st

from interface import componentes as ui
from interface import estado
from interface.formato import inteiro, plural
from interface.navegacao import exigir_resultado
from motor import exportacao
from motor.analise import DUPLICADO, LINHA_INTEIRA
from motor.tratamento import tratar

resultado = exigir_resultado("Exportação")
problemas = resultado.problemas
prefixo = PurePath(resultado.base.nome).stem


def baixar(rotulo: str, conteudo: bytes, sufixo: str, principal: bool = False) -> None:
    nome = f"{prefixo}_{sufixo}.xlsx"
    st.download_button(
        rotulo, conteudo, file_name=nome, key=f"baixar_{sufixo}", icon=":material/download:",
        type="primary" if principal else "secondary",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        on_click=lambda: st.session_state.update(aviso="Planilha gerada. Confira seus downloads."),
    )


ui.titulo("Exportação", f"Arquivos em Excel gerados a partir de {resultado.base.rotulo}.")

esquerda, direita = st.columns(2, gap="medium")
with esquerda, ui.painel("analisada"):
    ui.secao("Base analisada", "Todos os registros com os valores originais, a situação de cada um e as "
             "células com problema destacadas.")
    with st.spinner("Preparando a base analisada…"):
        arquivo = estado.exportacao("analisada", lambda: exportacao.exportar_base_analisada(resultado))
    baixar("Baixar base analisada", arquivo, "analisada")
with direita, ui.painel("inconsistencias"):
    ui.secao("Inconsistências", "Lista completa com linha, coluna, valor, descrição e sugestão, além dos "
             "totais por tipo e por coluna.")
    with st.spinner("Preparando as inconsistências…"):
        arquivo = estado.exportacao("inconsistencias", lambda: exportacao.exportar_inconsistencias(resultado))
    baixar("Baixar inconsistências", arquivo, "inconsistencias")

with ui.painel("tratada"):
    ui.secao("Base tratada", "Padroniza espaços, grafias, códigos, datas e números quando há uma única "
             "leitura possível. O que depende de decisão permanece como está, indicado na coluna Pendências.")
    identicos = int(((problemas["Tipo"] == DUPLICADO) & (problemas["Coluna"] == LINHA_INTEIRA)).sum())
    separar = False
    if identicos:
        separar = st.checkbox(
            f"Mover {plural(identicos, 'registro repetido', 'registros repetidos')} para uma aba separada",
            help="A primeira ocorrência fica na base tratada. As repetições vão para a aba "
                 "“Duplicados separados”; nada é apagado.")
    with st.spinner("Preparando a base tratada…"):
        tratada = estado.exportacao(f"tratamento_{separar}", lambda: tratar(resultado, separar))
        arquivo = estado.exportacao(
            f"tratada_{separar}", lambda: exportacao.exportar_base_tratada(resultado, tratada))

    ui.indicadores([
        ("Registros na base tratada", inteiro(len(tratada.dados)),
         f"{inteiro(len(tratada.separados))} em aba separada" if separar else "nenhum registro removido"),
        ("Células corrigidas", inteiro(len(tratada.alteracoes)), "todas listadas na aba Alterações"),
        ("Registros com pendências", inteiro(tratada.com_pendencia), "precisam de conferência"),
    ])
    if len(tratada.alteracoes):
        with st.expander("Conferir as alterações antes de baixar"):
            st.dataframe(tratada.alteracoes, hide_index=True, height=320)
    if len(tratada.conversoes):
        with st.expander("Colunas convertidas de texto para número ou data"):
            st.dataframe(tratada.conversoes, hide_index=True)
    baixar("Baixar base tratada", arquivo, "tratada", principal=True)
