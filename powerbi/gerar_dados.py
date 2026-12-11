"""Gera 12 meses de faturamento da HidroGestão e trata cada lote com o DataFlow.

Uso: python powerbi/gerar_dados.py [pasta de saída]

Cada mês é gravado como um CSV bruto com erros, lido pelo motor do DataFlow,
analisado e tratado. O Power BI recebe só o que passou na conferência; o
restante é contado nas tabelas de qualidade. Todos os dados são fictícios.
"""

from __future__ import annotations

import csv
import random
import sys
import tempfile
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from motor import leitura  # noqa: E402
from motor.analise import TIPOS, analisar  # noqa: E402
from motor.tratamento import tratar  # noqa: E402
from scripts.gerar_demo import (  # noqa: E402
    CADASTRO, CATEGORIA, CATEGORIAS, CODIGO, CONSUMO, NOME, REGIAO, SITUACAO, VALOR,
    gerar_clientes, gravar_csv, inserir_inconsistencias,
)

SEMENTE = 2026
MESES = [date(2025, 12, 1)] + [date(2026, m, 1) for m in range(1, 12)]
REAJUSTE = (date(2026, 7, 1), 1.052)
# Consumo sobe no verão e cai no inverno.
SAZONAL = {1: 1.13, 2: 1.10, 3: 1.06, 4: 1.00, 5: 0.94, 6: 0.89, 7: 0.88, 8: 0.93, 9: 0.99,
           10: 1.03, 11: 1.06, 12: 1.10}
ATRASO_REGIAO = {"Norte": 1.35, "Sul": 0.75, "Leste": 1.0, "Oeste": 1.6, "Centro": 0.65}
ATRASO_CATEGORIA = {"Residencial": 1.0, "Comercial": 1.25, "Industrial": 0.5, "Pública": 0.8}
# Parcela dos erros que permanece em cada lote: o preenchimento melhora ao longo do ano.
ERROS = [1.0, 0.97, 0.92, 0.95, 0.84, 0.78, 0.71, 0.74, 0.60, 0.52, 0.47, 0.38]


def clientes_com_entrada(sorteio: random.Random) -> list[dict]:
    """Parte dos clientes passa a ser atendida durante o período."""
    clientes = gerar_clientes(sorteio)
    for cliente in clientes:
        cliente["fator"] = sorteio.gauss(1, 0.1)
        _, minimo, maximo, _, _ = CATEGORIAS[cliente[CATEGORIA]]
        cliente["base"] = sorteio.triangular(minimo, maximo, minimo + (maximo - minimo) * 0.3)
    for cliente in sorteio.sample(clientes, 110):
        cliente[CADASTRO] = date(2025, 12, 10) + timedelta(days=sorteio.randrange(310))
    return clientes


def faturar(clientes: list[dict], mes: date, idade: int, sorteio: random.Random) -> list[dict]:
    registros = []
    reajuste = REAJUSTE[1] if mes >= REAJUSTE[0] else 1
    for cliente in clientes:
        if cliente[CADASTRO] >= mes:
            continue
        _, _, _, fixa, por_m3 = CATEGORIAS[cliente[CATEGORIA]]
        consumo = round(max(2, cliente["base"] * SAZONAL[mes.month] * sorteio.gauss(1, 0.07)), 1)
        risco = ATRASO_REGIAO[cliente[REGIAO]] * ATRASO_CATEGORIA[cliente[CATEGORIA]]
        atraso = 0.075 * risco * max(0.42, 1.12 - 0.07 * idade)
        aberto = {0: 0.15, 1: 0.05, 2: 0.015}.get(idade, 0)
        sorte = sorteio.random()
        registros.append({
            **{c: cliente[c] for c in (CODIGO, NOME, REGIAO, CATEGORIA, CADASTRO)},
            CONSUMO: consumo,
            VALOR: round((fixa + consumo * por_m3) * reajuste, 2),
            SITUACAO: "Em atraso" if sorte < atraso else "Em aberto" if sorte < atraso + aberto else "Pago",
        })
    return registros


def com_erros(registros: list[dict], parcela: float, sorteio: random.Random) -> list[dict]:
    """Insere as inconsistências da base demonstrativa e mantém só uma parcela delas."""
    alterados, marcas = inserir_inconsistencias(registros, sorteio, csv_texto=True)
    remover = set()
    for linha, _, _ in marcas:
        if sorteio.random() < parcela:
            continue
        i = linha - 2
        if i < len(registros):
            alterados[i] = dict(registros[i])
        else:
            remover.add(i)
    return [r for i, r in enumerate(alterados) if i not in remover]


def processar_lote(caminho: Path):
    grade = leitura.ler_grade(caminho.name, caminho.read_bytes())
    base = leitura.montar_base(caminho.name, None, grade, leitura.sugerir_cabecalho(grade))
    resultado = analisar(base, agora=datetime(2026, 12, 10))
    return resultado, tratar(resultado, separar_duplicados=True)


def gravar(caminho: Path, cabecalho: list[str], linhas) -> None:
    with caminho.open("w", encoding="utf-8", newline="") as arquivo:
        escritor = csv.writer(arquivo)
        escritor.writerow(cabecalho)
        escritor.writerows(linhas)


def mais_comum(valores: Counter):
    return valores.most_common(1)[0][0] if valores else "Não informado"


def gerar(saida: Path) -> None:
    saida.mkdir(parents=True, exist_ok=True)
    sorteio = random.Random(SEMENTE)
    clientes = clientes_com_entrada(sorteio)
    atributos: dict[str, dict[str, Counter]] = defaultdict(lambda: defaultdict(Counter))
    faturas, lotes, qualidade, metas = [], [], [], []

    with tempfile.TemporaryDirectory() as temporaria:
        for n, mes in enumerate(MESES):
            registros = faturar(clientes, mes, len(MESES) - 1 - n, sorteio)
            bruto = Path(temporaria) / f"faturamento_{mes:%Y_%m}.csv"
            gravar_csv(bruto, com_erros(registros, ERROS[n], sorteio))
            resultado, tratada = processar_lote(bruto)

            por_regiao, vistos, carregadas = Counter(), set(), 0
            for registro, pendencia in zip(tratada.dados.to_dict("records"), tratada.pendencias):
                codigo = registro[CODIGO]
                for campo in (NOME, REGIAO, CATEGORIA, CADASTRO):
                    if f"{campo}:" not in pendencia and registro[campo] is not None:
                        atributos[codigo][campo][registro[campo]] += 1
                # Erros só no cadastro são resolvidos pelos outros meses; os da fatura ficam retidos.
                retida = any(f"{c}:" in pendencia for c in (CODIGO, CONSUMO, VALOR, SITUACAO))
                if retida or codigo in vistos:
                    continue
                vistos.add(codigo)
                carregadas += 1
                faturas.append((mes, codigo, registro[CONSUMO], registro[VALOR], registro[SITUACAO]))

            contagem = Counter(resultado.problemas["Tipo"])
            qualidade += [(mes, tipo, contagem[tipo]) for tipo in TIPOS]
            lotes.append((mes, resultado.total, resultado.validos, len(tratada.alteracoes),
                          len(tratada.separados), carregadas))
            for registro in registros:
                por_regiao[registro[REGIAO]] += registro[VALOR]
            metas += [(mes, regiao, round(total * sorteio.uniform(0.96, 1.05), -2))
                      for regiao, total in sorted(por_regiao.items())]

    codigos = sorted({f[1] for f in faturas})
    gravar(saida / "clientes.csv", ["Codigo", "Cliente", "Regiao", "Categoria", "Cadastro"], (
        (c, mais_comum(atributos[c][NOME]), mais_comum(atributos[c][REGIAO]),
         mais_comum(atributos[c][CATEGORIA]), f"{mais_comum(atributos[c][CADASTRO]):%Y-%m-%d}")
        for c in codigos))
    gravar(saida / "faturas.csv", ["Mes", "Codigo", "Consumo", "Valor", "Situacao"], faturas)
    gravar(saida / "metas.csv", ["Mes", "Regiao", "Meta"], metas)
    gravar(saida / "lotes.csv",
           ["Mes", "Recebidos", "Validos", "Corrigidas", "Duplicados", "Carregados"], lotes)
    gravar(saida / "inconsistencias.csv", ["Mes", "Tipo", "Quantidade"], qualidade)
    print(f"{len(codigos)} clientes, {len(faturas)} faturas")
    for lote in lotes:
        print(*lote)


if __name__ == "__main__":
    gerar(Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parent / "dados")
