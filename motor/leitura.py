"""Leitura de arquivos Excel e CSV preservando os valores originais.

Nada é convertido aqui: o CSV é lido como texto e o Excel mantém os tipos
gravados na planilha. Cada registro guarda o número da linha no arquivo de
origem, para que um problema possa ser localizado exatamente onde está.
"""

from __future__ import annotations

import csv
import io
import zipfile
from dataclasses import dataclass, field
from pathlib import PurePath

import pandas as pd
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

EXTENSOES = ("xlsx", "xlsm", "csv")
LIMITE_LINHAS = 1_000_000  # abaixo do máximo de uma aba do Excel
LINHAS_PARA_CABECALHO = 20


class ErroLeitura(Exception):
    """Problema de leitura com mensagem pronta para o usuário."""


@dataclass
class Base:
    """Tabela lida de um arquivo. ``linhas[i]`` é a linha de origem do registro i."""

    nome: str
    aba: str | None
    dados: pd.DataFrame
    linhas: list[int]
    linha_cabecalho: int
    avisos: list[str] = field(default_factory=list)

    @property
    def rotulo(self) -> str:
        return f"{self.nome} · {self.aba}" if self.aba else self.nome


def extensao(nome: str) -> str:
    return PurePath(nome).suffix.lower().lstrip(".")


def listar_abas(nome: str, conteudo: bytes) -> list[str]:
    """Abas visíveis de um arquivo Excel; lista vazia para CSV."""
    if extensao(nome) == "csv":
        return []
    livro = _abrir_excel(nome, conteudo)
    try:
        return [aba.title for aba in livro.worksheets if aba.sheet_state == "visible"]
    finally:
        livro.close()


def ler_grade(nome: str, conteudo: bytes, aba: str | None = None) -> list[tuple[int, list]]:
    """Todas as linhas do arquivo como pares (número da linha, valores)."""
    if not conteudo:
        raise ErroLeitura("O arquivo está vazio.")
    if extensao(nome) == "csv":
        grade = _ler_csv(conteudo)
    elif extensao(nome) in EXTENSOES:
        grade = _ler_excel(nome, conteudo, aba)
    else:
        raise ErroLeitura("Formato não aceito. Envie um arquivo .xlsx, .xlsm ou .csv.")
    if not any(_preenchidas(valores) for _, valores in grade):
        raise ErroLeitura("Não há dados para ler neste arquivo ou nesta aba.")
    return grade


def sugerir_cabecalho(grade: list[tuple[int, list]]) -> int:
    """Primeira linha com a maior parte das colunas preenchida.

    Relatórios exportados costumam trazer título e filtros antes da tabela.
    """
    inicio = grade[:LINHAS_PARA_CABECALHO]
    maximo = max(_preenchidas(valores) for _, valores in inicio)
    for numero, valores in inicio:
        if maximo and _preenchidas(valores) >= max(1, 0.6 * maximo):
            return numero
    return grade[0][0]


def montar_base(
    nome: str, aba: str | None, grade: list[tuple[int, list]], linha_cabecalho: int
) -> Base:
    cabecalho = next((v for n, v in grade if n == linha_cabecalho), None)
    if cabecalho is None or not _preenchidas(cabecalho):
        raise ErroLeitura(f"A linha {linha_cabecalho} está vazia e não pode ser o cabeçalho.")

    corpo = [(n, v) for n, v in grade if n > linha_cabecalho]
    while corpo and not _preenchidas(corpo[-1][1]):
        corpo.pop()
    if not corpo:
        raise ErroLeitura("O cabeçalho foi encontrado, mas não há registros abaixo dele.")
    if len(corpo) > LIMITE_LINHAS:
        raise ErroLeitura("O arquivo passa de 1 milhão de linhas. Divida-o antes de importar.")

    largura = max(_ultima_preenchida(v) for v in [cabecalho, *(v for _, v in corpo)])
    avisos = []
    largura_cabecalho = _ultima_preenchida(cabecalho)
    if largura > largura_cabecalho:
        avisos.append(
            "Há valores em colunas sem título. Elas foram mantidas com nomes como "
            f"“Coluna {largura_cabecalho + 1}”; confira se o separador e o cabeçalho estão corretos."
        )

    registros = [(list(v) + [None] * largura)[:largura] for _, v in corpo]
    dados = pd.DataFrame(registros, columns=_nomes_unicos(cabecalho, largura), dtype=object)
    return Base(nome, aba, dados, [n for n, _ in corpo], linha_cabecalho, avisos)


def esta_em_branco(valor) -> bool:
    return valor is None or valor != valor or (isinstance(valor, str) and not valor.strip())


def _preenchidas(valores: list) -> int:
    return sum(not esta_em_branco(v) for v in valores)


def _ultima_preenchida(valores: list) -> int:
    for posicao in range(len(valores), 0, -1):
        if not esta_em_branco(valores[posicao - 1]):
            return posicao
    return 0


def _nomes_unicos(cabecalho: list, largura: int) -> list[str]:
    nomes: list[str] = []
    usados: set[str] = set()
    for i in range(largura):
        valor = cabecalho[i] if i < len(cabecalho) else None
        base = f"Coluna {i + 1}" if esta_em_branco(valor) else " ".join(str(valor).split())
        nome, repeticao = base, 2
        while nome in usados:
            nome, repeticao = f"{base} ({repeticao})", repeticao + 1
        usados.add(nome)
        nomes.append(nome)
    return nomes


def _abrir_excel(nome: str, conteudo: bytes):
    if extensao(nome) == "xls":
        raise ErroLeitura("O formato .xls é antigo. Salve o arquivo como .xlsx e envie novamente.")
    try:
        # data_only lê o resultado das fórmulas; macros nunca são executadas.
        return load_workbook(io.BytesIO(conteudo), read_only=True, data_only=True)
    except (InvalidFileException, zipfile.BadZipFile, KeyError, ValueError, OSError) as erro:
        raise ErroLeitura(
            "Não foi possível abrir a planilha. Ela pode estar corrompida, protegida por "
            "senha ou ter sido renomeada para .xlsx."
        ) from erro


def _ler_excel(nome: str, conteudo: bytes, aba: str | None) -> list[tuple[int, list]]:
    livro = _abrir_excel(nome, conteudo)
    try:
        folha = livro[aba] if aba else livro.worksheets[0]
        folha.reset_dimensions()  # alguns sistemas gravam dimensões erradas
        return [(n, list(v)) for n, v in enumerate(folha.iter_rows(values_only=True), start=1)]
    except (KeyError, IndexError, ValueError, zipfile.BadZipFile) as erro:
        raise ErroLeitura("Não foi possível ler esta aba da planilha.") from erro
    finally:
        livro.close()


def _ler_csv(conteudo: bytes) -> list[tuple[int, list]]:
    texto = _decodificar(conteudo)
    leitor = csv.reader(io.StringIO(texto, newline=""), delimiter=_separador(texto))
    grade: list[tuple[int, list]] = []
    try:
        anterior = 0
        for valores in leitor:
            # line_num aponta o fim do registro; textos com quebra ocupam várias linhas.
            grade.append((anterior + 1, valores))
            anterior = leitor.line_num
    except csv.Error as erro:
        raise ErroLeitura(f"O CSV está malformado perto da linha {leitor.line_num}.") from erro
    return grade


def _decodificar(conteudo: bytes) -> str:
    if conteudo.startswith((b"\xff\xfe", b"\xfe\xff")):
        codificacoes = ("utf-16",)
    else:
        codificacoes = ("utf-8-sig", "cp1252", "latin-1")
    for codificacao in codificacoes:
        try:
            texto = conteudo.decode(codificacao)
        except UnicodeDecodeError:
            continue
        if "\x00" in texto:
            break
        return texto
    raise ErroLeitura("O conteúdo não parece ser um arquivo CSV de texto.")


def _separador(texto: str) -> str:
    """Separador que produz a divisão mais consistente nas primeiras linhas."""
    amostra = [linha for linha in texto.splitlines()[:50] if linha.strip()]
    melhor, nota_melhor = ",", (0.0, 0)
    for candidato in (";", ",", "\t", "|"):
        larguras = [len(v) for v in csv.reader(amostra, delimiter=candidato)]
        if not larguras:
            continue
        comum = max(set(larguras), key=larguras.count)
        if comum < 2:
            continue
        nota = (larguras.count(comum) / len(larguras), comum)
        if nota > nota_melhor:
            melhor, nota_melhor = candidato, nota
    return melhor
