"""Gera a base fictícia da HidroGestão, sempre igual para a mesma semente.

Uso: python scripts/gerar_demo.py

Cada inconsistência é inserida em um registro diferente e anotada no gabarito,
que os testes comparam com o resultado da análise.
"""

from __future__ import annotations

import csv
import random
from datetime import date, datetime, timedelta
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter

SEMENTE = 2026
REGISTROS = 1200
PASTA = Path(__file__).resolve().parent.parent / "dados_demo"

CODIGO, NOME, REGIAO, CATEGORIA, CADASTRO, CONSUMO, VALOR, SITUACAO = COLUNAS = [
    "Código do cliente", "Nome do cliente", "Região", "Categoria de consumo",
    "Data de cadastro", "Consumo mensal (m³)", "Valor da fatura (R$)", "Situação do pagamento",
]

NOMES = """Ana Beatriz Bruno Camila Carlos Daniela Diego Eduardo Fernanda Gabriel Helena Igor
Isabela João Juliana Larissa Leonardo Luciana Marcelo Mariana Mateus Natália Otávio Patrícia
Paulo Rafael Renata Rodrigo Sílvia Tatiane Thiago Vanessa Vinícius""".split()
SOBRENOMES = """Almeida Andrade Barbosa Batista Campos Cardoso Carvalho Correia Costa Dias Duarte
Farias Fernandes Ferreira Freitas Gomes Lima Lopes Machado Martins Melo Mendes Moreira Nogueira
Oliveira Pereira Ramos Ribeiro Rocha Santana Teixeira Vieira""".split()
RAMOS = ["Padaria", "Mercado", "Farmácia", "Restaurante", "Oficina", "Papelaria", "Clínica", "Hotel"]
INDUSTRIAS = ["Laticínios", "Metalúrgica", "Têxtil", "Cerâmica", "Embalagens"]
ORGAOS = ["Escola Municipal", "Unidade de Saúde", "Centro Comunitário", "Biblioteca"]
REGIOES = ["Norte", "Sul", "Leste", "Oeste", "Centro"]
# categoria: (peso, consumo mínimo, consumo máximo, tarifa fixa, tarifa por m³)
CATEGORIAS = {
    "Residencial": (78, 4, 38, 24.90, 5.42),
    "Comercial": (14, 10, 120, 48.50, 8.17),
    "Industrial": (4, 150, 900, 180.00, 9.86),
    "Pública": (4, 30, 260, 62.00, 7.05),
}


def formatar_br(valor: float) -> str:
    return f"{valor:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")


def gerar_clientes(sorteio: random.Random) -> list[dict]:
    clientes = []
    pesos = [c[0] for c in CATEGORIAS.values()]
    for i in range(REGISTROS):
        categoria = sorteio.choices(list(CATEGORIAS), pesos)[0]
        sobrenomes = sorteio.sample(SOBRENOMES, 2)
        nome = {
            "Residencial": f"{sorteio.choice(NOMES)} {' '.join(sobrenomes)}",
            "Comercial": f"{sorteio.choice(RAMOS)} {sobrenomes[0]}",
            "Industrial": f"{sorteio.choice(INDUSTRIAS)} {sobrenomes[0]} Ltda.",
            "Pública": f"{sorteio.choice(ORGAOS)} {' '.join(sobrenomes)}",
        }[categoria]
        clientes.append({
            CODIGO: f"HG-{i + 1:05d}",
            NOME: nome,
            REGIAO: sorteio.choices(REGIOES, [26, 22, 20, 14, 18])[0],
            CATEGORIA: categoria,
            CADASTRO: date(2008, 1, 1) + timedelta(days=sorteio.randrange(6500)),
        })
    return clientes


def gerar_mes(clientes: list[dict], sorteio: random.Random) -> list[dict]:
    registros = []
    for cliente in clientes:
        _, minimo, maximo, fixa, por_m3 = CATEGORIAS[cliente[CATEGORIA]]
        consumo = round(sorteio.triangular(minimo, maximo, minimo + (maximo - minimo) * 0.3), 1)
        registros.append({
            **cliente,
            CONSUMO: consumo,
            VALOR: round(fixa + consumo * por_m3, 2),
            SITUACAO: sorteio.choices(["Pago", "Em aberto", "Em atraso"], [76, 15, 9])[0],
        })
    return registros


def inserir_inconsistencias(
    registros: list[dict], sorteio: random.Random, csv_texto: bool
) -> tuple[list[dict], list[tuple[int, str, str]]]:
    """Devolve os registros alterados e o gabarito (linha do arquivo, coluna, tipo)."""
    registros = [dict(r) for r in registros]
    livres = sorteio.sample(range(20, len(registros)), len(registros) - 20)
    marcas: list[tuple[int, str, str]] = []

    def aplicar(quantidade, coluna, tipo, alterar):
        for _ in range(quantidade):
            i = livres.pop()
            registros[i][coluna] = alterar(registros[i][coluna])
            marcas.append((i, coluna, tipo))

    ausente, data_invalida = "Valor ausente", "Data inválida"
    formato, tipo_errado = "Problema de formatação", "Tipo de dado inconsistente"

    aplicar(14, SITUACAO, ausente, lambda v: None)
    aplicar(11, REGIAO, ausente, lambda v: None)
    aplicar(9, VALOR, ausente, lambda v: None)
    aplicar(6, CONSUMO, ausente, lambda v: "N/A")
    aplicar(4, NOME, ausente, lambda v: "   ")

    aplicar(5, CADASTRO, data_invalida, lambda v: f"31/02/{v.year}")
    aplicar(4, CADASTRO, data_invalida, lambda v: f"{v.day:02d}/13/{v.year}")
    aplicar(3, CADASTRO, data_invalida, lambda v: v.replace(year=v.year + 40, day=1))

    aplicar(8, VALOR, "Valor negativo indevido", lambda v: -v)
    aplicar(6, CONSUMO, "Valor negativo indevido", lambda v: -v)

    aplicar(13, CATEGORIA, formato, lambda v: sorteio.choice([v.upper(), v.lower()]))
    aplicar(10, REGIAO, formato, lambda v: f" {v} ")
    aplicar(8, NOME, formato, lambda v: v.replace(" ", "  ", 1))
    aplicar(9, CODIGO, formato, lambda v: sorteio.choice([v.lower(), v.replace("-", ""), v.replace("-", " ")]))
    aplicar(3, CODIGO, formato, lambda v: v.replace("HG-", "HG-X"))
    aplicar(10, VALOR, formato, lambda v: f"R$ {formatar_br(v)}")
    aplicar(12, CADASTRO, formato, lambda v: v.strftime("%Y-%m-%d" if csv_texto else "%d/%m/%Y"))

    aplicar(6, CONSUMO, tipo_errado, lambda v: sorteio.choice(["sem leitura", "estimado"]))
    aplicar(4, NOME, tipo_errado, lambda v: str(sorteio.randrange(10_000, 99_999)))
    aplicar(3, CADASTRO, tipo_errado, lambda v: "não informado")

    # Duplicidades: cópias exatas e códigos repetidos com outro valor, no fim do arquivo.
    for _ in range(12):
        marcas.append((len(registros), "Linha inteira", "Registro duplicado"))
        registros.append(dict(registros[livres.pop()]))
    for _ in range(7):
        copia = dict(registros[livres.pop()])
        copia[VALOR] = round(copia[VALOR] * 1.1 + 1, 2)
        marcas.append((len(registros), CODIGO, "Registro duplicado"))
        registros.append(copia)

    return registros, [(i + 2, coluna, tipo) for i, coluna, tipo in marcas]


def gravar_excel(caminho: Path, abas: dict[str, list[dict]]) -> None:
    livro = Workbook()
    livro.remove(livro.active)
    livro.properties.created = livro.properties.modified = datetime(2026, 12, 1)
    for titulo, registros in abas.items():
        aba = livro.create_sheet(titulo)
        aba.append(COLUNAS)
        for registro in registros:
            aba.append([registro[c] for c in COLUNAS])
        for i, largura in enumerate([18, 36, 12, 22, 18, 21, 21, 24], start=1):
            aba.column_dimensions[get_column_letter(i)].width = largura
            aba.cell(1, i).font = Font(bold=True)
        for celula in aba["E"][1:]:
            celula.number_format = "dd/mm/yyyy"
        aba.freeze_panes = "A2"
    livro.save(caminho)


def gravar_csv(caminho: Path, registros: list[dict]) -> None:
    def texto(coluna, valor):
        if isinstance(valor, date):
            return valor.strftime("%d/%m/%Y")
        if isinstance(valor, float):
            return formatar_br(valor) if coluna == VALOR else f"{valor:.1f}".replace(".", ",")
        return valor

    with caminho.open("w", encoding="utf-8-sig", newline="") as arquivo:
        escritor = csv.writer(arquivo, delimiter=";")
        escritor.writerow(COLUNAS)
        escritor.writerows([texto(c, r[c]) for c in COLUNAS] for r in registros)


def gerar(pasta: Path = PASTA) -> dict[str, list[tuple[int, str, str]]]:
    """Grava os arquivos e devolve o gabarito de cada base."""
    pasta.mkdir(parents=True, exist_ok=True)
    sorteio = random.Random(SEMENTE)
    clientes = gerar_clientes(sorteio)
    novembro, gabarito_nov = inserir_inconsistencias(gerar_mes(clientes, sorteio), sorteio, False)
    outubro, gabarito_out = inserir_inconsistencias(gerar_mes(clientes, sorteio), sorteio, False)
    setembro, gabarito_set = inserir_inconsistencias(gerar_mes(clientes, sorteio), sorteio, True)
    gravar_excel(pasta / "hidrogestao_faturamento.xlsx",
                 {"Novembro 2026": novembro, "Outubro 2026": outubro})
    gravar_csv(pasta / "hidrogestao_setembro.csv", setembro)
    return {"Novembro 2026": gabarito_nov, "Outubro 2026": gabarito_out, "csv": gabarito_set}


if __name__ == "__main__":
    for origem, marcas in gerar().items():
        print(f"{origem}: {len(marcas)} inconsistências inseridas")
