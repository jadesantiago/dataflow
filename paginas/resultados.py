import streamlit as st

from interface import componentes as ui
from interface import graficos
from interface.formato import inteiro, percentual
from interface.navegacao import EXPORTACAO, exigir_resultado
from motor.analise import COLUNAS_PROBLEMAS, EXPLICACOES, LINHA_INTEIRA, resumo_por_tipo
from motor.valores import exibir, normalizar

resultado = exigir_resultado("Resultados")
problemas, base = resultado.problemas, resultado.base

ui.titulo("Resultados", "Cada inconsistência com a linha e a coluna em que aparece no arquivo de origem.")
if problemas.empty:
    st.success("Nenhuma inconsistência foi encontrada com as regras utilizadas.",
               icon=":material/check_circle:")
    st.stop()

with ui.painel("filtros"):
    campo_tipo, campo_coluna, campo_busca = st.columns([3, 3, 2])
    contagem = resumo_por_tipo(problemas).set_index("Tipo")["Inconsistências"]
    tipos = campo_tipo.multiselect(
        "Tipo de inconsistência", [t for t in contagem.index if contagem[t]],
        format_func=lambda t: f"{t} ({inteiro(int(contagem[t]))})", placeholder="Todos os tipos", select_all=False)
    colunas = campo_coluna.multiselect(
        "Coluna", problemas["Coluna"].unique().tolist(), placeholder="Todas as colunas", select_all=False)
    busca = campo_busca.text_input("Buscar", placeholder="Valor, descrição ou linha")
    with st.expander("O que significa cada tipo"):
        ui.definicoes(EXPLICACOES)

filtrados = problemas
if tipos:
    filtrados = filtrados[filtrados["Tipo"].isin(tipos)]
if colunas:
    filtrados = filtrados[filtrados["Coluna"].isin(colunas)]
if termo := normalizar(busca):
    texto = filtrados["Valor encontrado"] + " " + filtrados["Descrição"] + " " + filtrados["Sugestão"]
    filtrados = filtrados[
        texto.map(normalizar).str.contains(termo, regex=False)
        | (filtrados["Linha"].astype(str) == termo)
    ]
filtrados = filtrados.reset_index(drop=True)

if filtrados.empty:
    st.info("Nenhuma inconsistência corresponde aos filtros. Remova algum deles para ampliar a busca.",
            icon=":material/filter_alt_off:")
    st.stop()

com_linha = filtrados[filtrados["posicao"] >= 0]
afetados = com_linha["posicao"].nunique()
ui.indicadores([
    ("Inconsistências exibidas", inteiro(len(filtrados)), f"de {inteiro(len(problemas))} encontradas"),
    ("Registros afetados", inteiro(afetados), f"{percentual(afetados / resultado.total)} da base"),
    ("Colunas afetadas", inteiro(filtrados.loc[filtrados["Coluna"] != LINHA_INTEIRA, "Coluna"].nunique()),
     f"de {inteiro(len(resultado.perfil))} na base"),
])

with ui.painel("tabela"):
    ui.secao("Inconsistências encontradas",
             "Marque a caixa à esquerda de uma ocorrência para consultar o registro original.")
    evento = st.dataframe(
        filtrados[COLUNAS_PROBLEMAS], hide_index=True, height=430,
        on_select="rerun", selection_mode="single-row",
        # A chave muda com os filtros para que a seleção não aponte para outra linha.
        key=f"tabela_{hash((tuple(tipos), tuple(colunas), termo, resultado.momento))}",
        column_config={
            "Linha": st.column_config.NumberColumn(width=70, help="Número da linha no arquivo original"),
            "Coluna": st.column_config.TextColumn(width=170),
            "Tipo": st.column_config.TextColumn(width=190),
            "Valor encontrado": st.column_config.TextColumn(width=140),
            "Descrição": st.column_config.TextColumn(width=330),
            "Sugestão": st.column_config.TextColumn(width=300),
        },
    )
    if selecao := evento.selection.rows:
        escolhido = filtrados.iloc[selecao[0]]
        posicao = int(escolhido["posicao"])
        if posicao < 0:
            st.info("Esta ocorrência se refere à coluna como um todo, não a um registro.")
        else:
            ui.secao(f"Registro original, linha {inteiro(base.linhas[posicao])}",
                     f"{escolhido['Descrição']} {escolhido['Sugestão']}")
            marcadas = set(problemas.loc[problemas["posicao"] == posicao, "Coluna"])
            ui.registro([(nome, exibir(valor), nome in marcadas)
                         for nome, valor in base.dados.iloc[posicao].items()])

if not com_linha.empty:
    with ui.painel("concentracao"):
        ui.secao("Onde os problemas se concentram",
                 "Inconsistências exibidas em cada trecho do arquivo. Um pico pode indicar um lote "
                 "digitado ou importado com erro.")
        graficos.concentracao(com_linha["Linha"], base.linhas[0], base.linhas[-1], "grafico_concentracao")

st.page_link(EXPORTACAO, label="Exportar os resultados", icon=":material/arrow_forward:")
