import io
from datetime import datetime

import pandas as pd
import pytest
from openpyxl import Workbook, load_workbook

from motor import analise as an
from motor import exportacao, leitura
from motor.analise import Regras, analisar
from motor.tratamento import tratar
from scripts import gerar_demo

AGORA = datetime(2026, 12, 10)


def ler(nome, conteudo, aba=None, cabecalho=None):
    grade = leitura.ler_grade(nome, conteudo, aba)
    return leitura.montar_base(nome, aba, grade, cabecalho or leitura.sugerir_cabecalho(grade))


def ler_csv(texto, codificacao="utf-8"):
    return ler("teste.csv", texto.encode(codificacao))


def excel(linhas, titulo="Dados"):
    livro = Workbook()
    livro.active.title = titulo
    for linha in linhas:
        livro.active.append(linha)
    memoria = io.BytesIO()
    livro.save(memoria)
    return memoria.getvalue()


def achados(resultado):
    p = resultado.problemas
    return {(None if pd.isna(a) else int(a), b, c) for a, b, c in zip(p["Linha"], p["Coluna"], p["Tipo"])}


# --- Base demonstrativa: o sistema deve encontrar exatamente o que foi inserido ---

@pytest.fixture(scope="module")
def demo(tmp_path_factory):
    pasta = tmp_path_factory.mktemp("demo")
    return pasta, gerar_demo.gerar(pasta)


@pytest.mark.parametrize("origem", ["Novembro 2026", "Outubro 2026", "csv"])
def test_demo_encontra_exatamente_o_gabarito(demo, origem):
    pasta, gabaritos = demo
    nome, aba = ("hidrogestao_setembro.csv", None) if origem == "csv" else (
        "hidrogestao_faturamento.xlsx", origem)
    resultado = analisar(ler(nome, (pasta / nome).read_bytes(), aba), agora=AGORA)
    esperado = set(gabaritos[origem])
    assert achados(resultado) == esperado
    assert len(resultado.problemas) == len(gabaritos[origem])
    assert resultado.total == 1219
    assert resultado.validos == 1219 - len({linha for linha, _, _ in esperado})


# --- Leitura ---

@pytest.mark.parametrize("separador", [",", ";", "\t", "|"])
def test_csv_detecta_separador(separador):
    base = ler_csv("nome;cidade;uf\nAna;Pará;MG\nRui;Sé;SP\n".replace(";", separador))
    assert base.dados.shape == (2, 3)


@pytest.mark.parametrize("codificacao", ["utf-8", "utf-8-sig", "cp1252", "utf-16"])
def test_csv_codificacoes(codificacao):
    base = ler_csv("região;situação\nSão João;Pública\n", codificacao)
    assert list(base.dados.columns) == ["região", "situação"]
    assert base.dados.iloc[0, 0] == "São João"


def test_csv_linha_de_origem_com_quebra_dentro_do_texto():
    base = ler_csv('nome;obs\nAna;"linha 1\nlinha 2"\nRui;ok\n')
    assert base.linhas == [2, 4]


def test_cabecalho_depois_do_titulo_do_relatorio():
    base = ler("r.xlsx", excel([["Relatório"], [], ["id", "nome", "valor"], [1, "Ana", 2.5]]))
    assert base.linha_cabecalho == 3
    assert base.linhas == [4]


def test_excel_lista_abas_visiveis():
    livro = Workbook()
    livro.active.title = "A"
    livro.create_sheet("B")
    livro.create_sheet("Oculta").sheet_state = "hidden"
    memoria = io.BytesIO()
    livro.save(memoria)
    assert leitura.listar_abas("x.xlsx", memoria.getvalue()) == ["A", "B"]


@pytest.mark.parametrize("nome,conteudo", [
    ("x.xlsx", b"isto nao e um excel"),
    ("x.xls", b"\xd0\xcf\x11\xe0"),
    ("x.csv", b""),
    ("x.csv", b"\n\n"),
    ("x.csv", b"a;b\n"),
    ("x.csv", b"\x00\x01\x02\x00"),
    ("x.pdf", b"%PDF"),
])
def test_arquivos_invalidos_geram_erro_compreensivel(nome, conteudo):
    with pytest.raises(leitura.ErroLeitura):
        leitura.listar_abas(nome, conteudo)
        ler(nome, conteudo)


def test_colunas_repetidas_e_sem_titulo():
    base = ler_csv("a;a;\n1;2;3\n")
    assert list(base.dados.columns) == ["a", "a (2)", "Coluna 3"]
    assert base.avisos


# --- Regras que não podem gerar alarme falso em arquivos reais ---

def test_base_limpa_nao_tem_inconsistencias():
    texto = "id,nome,valor,data\n" + "".join(
        f"{i},Cliente {chr(64 + i)},{i}.50,2026-01-{i:02d}\n" for i in range(1, 25))
    resultado = analisar(ler_csv(texto), agora=AGORA)
    assert resultado.problemas.empty
    assert resultado.qualidade == 1


def test_datas_americanas_sao_reconhecidas():
    texto = "nome,data\n" + "".join(f"P{chr(65 + i)},10/{i + 1:02d}/2026\n" for i in range(25))
    resultado = analisar(ler_csv(texto), agora=AGORA)
    assert resultado.perfil["data"].mes_primeiro
    assert resultado.problemas.empty
    assert tratar(resultado).dados["data"][2] == datetime(2026, 10, 3)


def test_coluna_de_codigo_repetido_nao_vira_chave():
    texto = "codigo cliente;valor\n" + "".join(f"{i % 5};{i},5\n" for i in range(50))
    resultado = analisar(ler_csv(texto), agora=AGORA)
    assert resultado.regras.chave is None
    assert resultado.problemas.empty


def test_saldo_negativo_nao_e_indevido_por_padrao():
    resultado = analisar(ler_csv("conta;saldo;valor pago\na;-5;1\nb;3;-2\nc;4;7\n"), agora=AGORA)
    assert achados(resultado) == {(3, "valor pago", an.NEGATIVO)}


def test_coluna_mista_gera_uma_unica_ocorrencia():
    resultado = analisar(ler_csv("x;y\na;10\nb;texto\nc;01/02/2026\nd;20\ne;outro\n"), agora=AGORA)
    assert achados(resultado) == {(None, "y", an.TIPO)}
    assert resultado.validos == 5


def test_linha_em_branco_no_meio():
    resultado = analisar(ler("x.xlsx", excel([["a", "b"], [1, 2], [None, None], [3, 4]])), agora=AGORA)
    assert achados(resultado) == {(3, an.LINHA_INTEIRA, an.AUSENTE)}


def test_regras_do_usuario_sao_respeitadas():
    base = ler_csv("codigo;obs;valor\n1;;-1\n2;x;2\n2;y;3\n")
    resultado = analisar(base, Regras(opcionais=["obs"], nao_negativas=[], chave="codigo"), AGORA)
    assert achados(resultado) == {(4, "codigo", an.DUPLICADO)}


# --- Tratamento ---

def test_tratamento_converte_sem_perder_informacao():
    base = ler_csv(
        "codigo;cidade;valor;data\n"
        + "".join(f"AB-{i:03d};Recife;1.2{i:02d},50;{i:02d}/03/2026\n" for i in range(1, 11))
        + "ab011; RECIFE ;R$ 99,90;2026-03-11\nAB-012;Recife;;31/02/2026\n")
    tratada = tratar(analisar(base, agora=AGORA))
    assert list(tratada.dados.iloc[0]) == ["AB-001", "Recife", 1201.5, datetime(2026, 3, 1)]
    assert list(tratada.dados.iloc[10]) == ["AB-011", "Recife", 99.9, datetime(2026, 3, 11)]
    assert tratada.dados.iloc[11]["data"] == "31/02/2026"
    assert "data: data inválida" in tratada.pendencias[11]
    assert not any(tratada.pendencias[:11])
    assert len(tratada.alteracoes) == 4


def test_zeros_a_esquerda_e_horario_sao_preservados():
    base = ler_csv("cep;momento\n" + "".join(f"0{i}310100;{i + 1:02d}/05/2026 14:3{i}\n" for i in range(9)))
    tratada = tratar(analisar(base, agora=AGORA))
    assert tratada.dados["cep"][3] == "03310100"
    assert tratada.dados["momento"][3] == datetime(2026, 5, 4, 14, 33)


def test_numero_ambiguo_nao_e_convertido():
    linhas = [["item", "valor"], *[[f"i{chr(97 + i)}", i + 0.5] for i in range(8)], ["iz", "1.234"]]
    resultado = analisar(ler("x.xlsx", excel(linhas)), agora=AGORA)
    assert achados(resultado) == {(10, "valor", an.FORMATACAO)}
    assert tratar(resultado).dados["valor"][8] == "1.234"


def test_duplicados_so_saem_da_aba_principal_quando_pedido():
    base = ler_csv("nome;nota\nAna;1\nRui;2\nAna;1\n")
    resultado = analisar(base, agora=AGORA)
    assert len(tratar(resultado).dados) == 3
    separada = tratar(resultado, separar_duplicados=True)
    assert separada.linhas == [2, 3]
    assert separada.linhas_separadas == [4]


# --- Exportação ---

def abrir(conteudo):
    return load_workbook(io.BytesIO(conteudo))


def test_exportacoes_do_demo(demo):
    pasta, gabaritos = demo
    nome = "hidrogestao_faturamento.xlsx"
    original = (pasta / nome).read_bytes()
    base = ler(nome, original, "Novembro 2026")
    resultado = analisar(base, agora=AGORA)

    analisada = abrir(exportacao.exportar_base_analisada(resultado))["Base analisada"]
    origem = abrir(original)["Novembro 2026"]
    assert analisada.max_row == origem.max_row
    for antes, depois in zip(origem.iter_rows(values_only=True), analisada.iter_rows(values_only=True)):
        assert depois[:8] == antes  # nenhum valor original foi alterado

    inconsistencias = abrir(exportacao.exportar_inconsistencias(resultado))
    assert inconsistencias["Inconsistências"].max_row == len(gabaritos["Novembro 2026"]) + 1

    tratada = tratar(resultado, separar_duplicados=True)
    livro = abrir(exportacao.exportar_base_tratada(resultado, tratada))
    assert livro["Base tratada"].max_row - 1 + livro["Duplicados separados"].max_row - 1 == 1219
    assert livro["Alterações"].max_row - 1 == len(tratada.alteracoes) == 62


def test_texto_com_cara_de_formula_continua_texto():
    resultado = analisar(ler_csv("nome;obs\nAna;=1+1\nRui;+55\n"), agora=AGORA)
    celula = abrir(exportacao.exportar_base_analisada(resultado))["Base analisada"]["B2"]
    assert (celula.value, celula.data_type) == ("=1+1", "s")


def test_base_com_colunas_iguais_as_de_controle():
    resultado = analisar(ler_csv("Situação;Linha de origem\nok;1\nok;2\n"), agora=AGORA)
    aba = abrir(exportacao.exportar_base_analisada(resultado))["Base analisada"]
    assert [c.value for c in aba[1]][:4] == [
        "Situação", "Linha de origem", "Linha de origem (DataFlow)", "Situação (DataFlow)"]
