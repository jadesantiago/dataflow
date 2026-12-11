"""Números e datas no padrão brasileiro."""


def inteiro(valor: int) -> str:
    return f"{valor:,}".replace(",", ".")


def percentual(fracao: float) -> str:
    # 99,96% não pode aparecer como 100% se ainda existe problema.
    pontos = fracao * 100
    if 99.9 < pontos < 100:
        pontos = 99.9
    return f"{pontos:.1f}%".replace(".", ",")


def plural(quantidade: int, singular: str, plural_: str) -> str:
    return f"{inteiro(quantidade)} {singular if quantidade == 1 else plural_}"
