import pandas as pd
import streamlit as st

from interface import componentes as ui
from interface import estado
from interface.formato import inteiro, plural
from interface.navegacao import DASHBOARD, RESULTADOS, botao_demonstracao
from motor.analise import Regras
from motor.leitura import ErroLeitura
from motor.perfil import NUMERO
from motor.valores import exibir

LINHAS_PREVIA = 50
SEM_CHAVE = "Não verificar"


def ao_trocar(funcao, chave):
    """Executa a troca e guarda o erro para mostrá-lo na página."""
    try:
        funcao(st.session_state[chave])
    except ErroLeitura as erro:
        st.session_state.leitura_erro = str(erro)


ui.titulo("Importação", "Envie uma planilha, confira a prévia e execute a análise. "
          "O arquivo original não é alterado.")

with ui.painel("envio"):
    enviado = st.file_uploader("Arquivo Excel ou CSV", type=["xlsx", "xlsm", "csv"], key="envio")
    if enviado and st.session_state.get("envio_lido") != enviado.file_id:
        st.session_state.update(envio_lido=enviado.file_id, envio_erro=None)
        try:
            with st.spinner("Lendo o arquivo…"):
                estado.carregar_arquivo(enviado.name, enviado.getvalue())
        except ErroLeitura as erro:
            st.session_state.envio_erro = str(erro)
    erro_envio = st.session_state.get("envio_erro") if enviado else None
    if erro_envio:
        st.error(f"O arquivo não foi importado. {erro_envio}", icon=":material/error:")
    with st.container(horizontal=True, vertical_alignment="center"):
        botao_demonstracao("demo_importacao")
        st.caption("Base fictícia da HidroGestão, com erros inseridos de propósito.")

base = estado.base()
if not base or erro_envio:
    st.stop()

versao = estado.versao()
with ui.painel("previa"):
    ui.secao(base.nome, f"{plural(len(base.dados), 'linha', 'linhas')} de dados e "
             f"{plural(len(base.dados.columns), 'coluna', 'colunas')}.")
    campo_aba, campo_cabecalho = st.columns(2)
    if not base.aba:
        campo_cabecalho = campo_aba  # CSV não tem abas
    else:
        chave_aba = f"aba_{versao}"
        campo_aba.selectbox(
            "Planilha (aba)", estado.abas(), index=estado.abas().index(base.aba), key=chave_aba,
            disabled=len(estado.abas()) == 1, on_change=ao_trocar, args=(estado.trocar_aba, chave_aba))
    chave_cabecalho = f"cabecalho_{versao}"
    campo_cabecalho.number_input(
        "Linha do cabeçalho", min_value=1, value=base.linha_cabecalho, key=chave_cabecalho,
        on_change=ao_trocar, args=(estado.trocar_cabecalho, chave_cabecalho),
        help="Linha do arquivo com os nomes das colunas. Ajuste se houver um título antes da tabela.")
    if erro := st.session_state.pop("leitura_erro", None):
        st.error(f"{erro} A leitura anterior foi mantida.", icon=":material/error:")
    for aviso in base.avisos:
        st.warning(aviso, icon=":material/info:")

    previa = base.dados.head(LINHAS_PREVIA).map(exibir)
    previa.index = pd.Index(base.linhas[:LINHAS_PREVIA], name="Linha")
    st.dataframe(previa, height=320)
    if len(base.dados) > LINHAS_PREVIA:
        st.caption(f"Prévia das primeiras {LINHAS_PREVIA} de {inteiro(len(base.dados))} linhas. "
                   "A análise usa a base completa.")

with ui.painel("regras"):
    ui.secao("Regras da análise",
             "Sugeridas pelo conteúdo das colunas. Ajuste o que for diferente na sua base.")
    regras, perfil, colunas = estado.regras_atuais(), estado.perfil(), list(base.dados.columns)
    campo_chave, campo_negativos, campo_opcionais = st.columns(3)
    # O índice evita confundir a opção "Não verificar" com uma coluna de mesmo nome.
    chave = campo_chave.selectbox(
        "Código que não pode se repetir", range(-1, len(colunas)),
        format_func=lambda i: SEM_CHAVE if i < 0 else colunas[i],
        index=colunas.index(regras.chave) + 1 if regras.chave else 0, key=f"chave_{versao}",
        help="Linhas totalmente idênticas são identificadas mesmo sem um código.")
    nao_negativas = campo_negativos.multiselect(
        "Não podem ser negativas", [c for c in colunas if perfil[c].tipo == NUMERO],
        default=regras.nao_negativas, key=f"positivas_{versao}", placeholder="Nenhuma coluna", select_all=False)
    opcionais = campo_opcionais.multiselect(
        "Podem ficar vazias", colunas, default=regras.opcionais, key=f"opcionais_{versao}",
        placeholder="Nenhuma coluna", select_all=False, help="Células vazias nestas colunas não contam como inconsistência.")

    if st.button("Analisar dados", type="primary", icon=":material/play_arrow:"):
        with st.spinner(f"Analisando {plural(len(base.dados), 'registro', 'registros')}…"):
            estado.executar_analise(Regras(opcionais, nao_negativas, colunas[chave] if chave >= 0 else None))
        st.session_state.analise_concluida = versao
        st.rerun()  # atualiza o menu lateral

    resultado = estado.resultado()
    if resultado and resultado.base is base and st.session_state.get("analise_concluida") == versao:
        st.success(f"Análise concluída: {plural(len(resultado.problemas), 'inconsistência', 'inconsistências')} "
                   f"em {plural(resultado.total, 'registro', 'registros')}.", icon=":material/check_circle:")
        with st.container(horizontal=True):
            st.page_link(DASHBOARD, label="Abrir o dashboard")
            st.page_link(RESULTADOS, label="Ver as inconsistências")
