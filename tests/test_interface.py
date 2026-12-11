"""Percorre as páginas reais do aplicativo com o simulador do Streamlit."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

RAIZ = Path(__file__).resolve().parent.parent
PAGINAS = ["dashboard", "importacao", "resultados", "exportacao"]


def abrir(**estado_inicial):
    app = AppTest.from_file(str(RAIZ / "app.py"), default_timeout=60)
    for chave, valor in estado_inicial.items():
        app.session_state[chave] = valor
    return app.run()


def botao(app, texto):
    return next(b for b in app.button if b.label == texto)


@pytest.mark.parametrize("pagina", PAGINAS)
def test_paginas_sem_arquivo(pagina):
    app = abrir().switch_page(f"paginas/{pagina}.py").run()
    assert not app.exception
    assert botao(app, "Carregar dados de demonstração")


def test_demonstracao_percorre_todas_as_paginas():
    app = botao(abrir(), "Carregar dados de demonstração").click().run()
    assert not app.exception
    assert app.session_state["resultado"].total == 1219

    for pagina in PAGINAS:
        app.switch_page(f"paginas/{pagina}.py").run()
        assert not app.exception, pagina


def test_trocar_aba_e_analisar_novamente():
    app = botao(abrir(), "Carregar dados de demonstração").click().run()
    app.switch_page("paginas/importacao.py").run()
    app.selectbox[0].select("Outubro 2026").run()
    assert app.session_state["base"].aba == "Outubro 2026"
    assert app.session_state["resultado"].base.aba == "Novembro 2026"
    botao(app, "Analisar dados").click().run()
    assert not app.exception
    assert app.session_state["resultado"].base.aba == "Outubro 2026"
    assert "167 inconsistências" in app.success[0].value


def test_cabecalho_invalido_mantem_a_base():
    app = botao(abrir(), "Carregar dados de demonstração").click().run()
    app.switch_page("paginas/importacao.py").run()
    app.number_input[0].set_value(99999).run()
    assert not app.exception
    assert "A leitura anterior foi mantida" in app.error[0].value
    assert app.session_state["base"].linha_cabecalho == 1


def test_filtros_de_resultados():
    app = botao(abrir(), "Carregar dados de demonstração").click().run()
    app.switch_page("paginas/resultados.py").run()
    app.multiselect[0].select("Data inválida").run()
    assert len(app.dataframe[0].value) == 12
    app.text_input[0].set_value("não existe isso").run()
    assert not app.exception
    assert "Nenhuma inconsistência corresponde" in app.info[0].value
