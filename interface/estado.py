"""Estado da sessão: arquivo carregado, base lida e último resultado."""

from __future__ import annotations

from pathlib import Path

import streamlit as st

from motor import leitura
from motor.analise import Regras, Resultado, analisar, sugerir_regras
from motor.leitura import Base
from motor.perfil import Coluna, perfilar

ARQUIVO_DEMO = Path(__file__).resolve().parent.parent / "dados_demo" / "hidrogestao_faturamento.xlsx"


def base() -> Base | None:
    return st.session_state.get("base")


def perfil() -> dict[str, Coluna]:
    return st.session_state.perfil


def resultado() -> Resultado | None:
    return st.session_state.get("resultado")


def abas() -> list[str]:
    return st.session_state.get("abas", [])


def versao() -> int:
    """Muda a cada nova leitura, para que os campos da página recomecem com as sugestões."""
    return st.session_state.get("versao", 0)


def carregar_arquivo(nome: str, conteudo: bytes) -> None:
    """Lê o arquivo. Em caso de erro, a base que já estava carregada é mantida."""
    novas_abas = leitura.listar_abas(nome, conteudo)
    erro = leitura.ErroLeitura("A planilha não tem abas visíveis.")
    for aba in novas_abas if leitura.extensao(nome) != "csv" else [None]:
        try:
            lida = _ler(nome, conteudo, aba)
        except leitura.ErroLeitura as falha:  # a primeira aba pode estar vazia
            erro = falha
            continue
        st.session_state.update(arquivo=(nome, conteudo), abas=novas_abas)
        _guardar(*lida)
        return
    raise erro


def trocar_aba(aba: str) -> None:
    _guardar(*_ler(*st.session_state.arquivo, aba))


def trocar_cabecalho(linha: int) -> None:
    atual, grade = base(), st.session_state.grade
    _guardar(grade, leitura.montar_base(atual.nome, atual.aba, grade, linha))


def regras_atuais() -> Regras:
    """Regras da última análise desta base ou, se não houver, as sugeridas."""
    ultimo = resultado()
    if ultimo and ultimo.base is base():
        return ultimo.regras
    return st.session_state.regras_sugeridas


def executar_analise(regras: Regras | None = None) -> None:
    novo = analisar(base(), regras or regras_atuais())
    st.session_state.update(resultado=novo, exportacoes={})


def carregar_demonstracao() -> None:
    carregar_arquivo(ARQUIVO_DEMO.name, ARQUIVO_DEMO.read_bytes())
    executar_analise()


def exportacao(chave: str, gerar):
    """Guarda cada arquivo gerado até a próxima análise."""
    guardadas = st.session_state.setdefault("exportacoes", {})
    if chave not in guardadas:
        guardadas[chave] = gerar()
    return guardadas[chave]


def _ler(nome, conteudo, aba):
    grade = leitura.ler_grade(nome, conteudo, aba)
    return grade, leitura.montar_base(nome, aba, grade, leitura.sugerir_cabecalho(grade))


def _guardar(grade, nova: Base) -> None:
    novo_perfil = perfilar(nova.dados)
    st.session_state.update(
        grade=grade, base=nova, perfil=novo_perfil, versao=versao() + 1,
        regras_sugeridas=sugerir_regras(nova.dados, novo_perfil),
    )
