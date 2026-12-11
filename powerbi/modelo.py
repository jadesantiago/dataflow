"""Gera o modelo semântico (TMDL) do painel."""
import json
import shutil
import sys
from pathlib import Path

RAIZ = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path("painel").resolve()
SM = RAIZ / "HidroGestao.SemanticModel"


def grava(caminho, texto):
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text(texto, encoding="utf-8", newline="\n")


def recua(texto, n):
    return "\n".join("\t" * n + l if l.strip() else "" for l in texto.strip("\n").split("\n"))


def coluna(nome, tipo, origem=None, fmt=None, ordem=None, oculta=False, soma="none"):
    q = f"'{nome}'" if not nome.isidentifier() or not nome.isascii() else nome
    s = f"\tcolumn {q}\n\t\tdataType: {tipo}\n"
    if fmt:
        s += f"\t\tformatString: {fmt}\n"
    if oculta:
        s += "\t\tisHidden\n"
    s += f"\t\tsummarizeBy: {soma}\n\t\tsourceColumn: {origem or nome}\n"
    if ordem:
        s += f"\t\tsortByColumn: {ordem}\n"
    return s + "\n"


def tabela(nome, colunas, m, oculta=False):
    s = f"table {nome}\n" + ("\tisHidden\n" if oculta else "") + "\n" + "".join(colunas)
    s += f"\tpartition {nome} = m\n\t\tmode: import\n\t\tsource =\n{recua(m, 4)}\n"
    grava(SM / "definition" / "tables" / f"{nome}.tmdl", s)


def csv_m(arquivo, tipos):
    t = ", ".join(f'{{"{c}", {tp}}}' for c, tp in tipos)
    return f'''let
    Fonte = Csv.Document(File.Contents(PastaDados & "\\{arquivo}"), [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]),
    Cabecalho = Table.PromoteHeaders(Fonte, [PromoteAllScalars = true]),
    Tipos = Table.TransformColumnTypes(Cabecalho, {{{t}}}, "en-US")
in
    Tipos'''


MEDIDAS = []


def medida(nome, dax, fmt=None, pasta=None, desc=None, url=False):
    MEDIDAS.append((nome, dax, fmt, pasta, desc, url))


REAL = '"R$ "#,0'
PCT = "0.0%"

# --- Base ---
medida("Faturamento", "SUM(fFaturas[Valor])", REAL, "1 Receita", "Valor total das faturas aprovadas na conferência.")
for n, s in (("Recebido", "Pago"), ("Em aberto", "Em aberto"), ("Em atraso", "Em atraso")):
    medida(n, f'VAR V = CALCULATE([Faturamento], KEEPFILTERS(fFaturas[Situacao] = "{s}"))\nRETURN\n    IF(NOT ISBLANK([Faturamento]), V + 0)', REAL, "1 Receita")
medida("Arrecadação %", "DIVIDE([Recebido], [Faturamento])", PCT, "1 Receita", "Parte do faturamento já recebida.")
medida("Inadimplência %", "DIVIDE([Em atraso], [Faturamento])", PCT, "1 Receita", "Valor em atraso dividido pelo faturamento.")
medida("Meta de faturamento", """
IF(
    ISFILTERED(dCliente[Categoria]) || ISFILTERED(dCliente[Cliente]),
    BLANK(),
    SUM(fMetas[Meta])
)""", REAL, "1 Receita", "A meta é definida por mês e região; não existe por categoria.")
medida("Consumo m³", "SUM(fFaturas[Consumo])", '#,0', "1 Receita")
medida("Faturas", "COUNTROWS(fFaturas)", '#,0', "1 Receita")
medida("Faturas em atraso", 'CALCULATE([Faturas], KEEPFILTERS(fFaturas[Situacao] = "Em atraso")) + 0', '#,0', "1 Receita")
medida("Ticket médio", "DIVIDE([Faturamento], [Faturas])", '"R$ "#,0.00', "1 Receita")
medida("Em atraso, 10 maiores", """
VAR Atual = [Em atraso]
VAR Todos = CALCULATETABLE(ADDCOLUMNS(VALUES(dCliente[Codigo]), "@v", [Em atraso]), ALLSELECTED())
VAR Corte = MINX(TOPN(10, Todos, [@v], DESC), [@v])
RETURN
    IF(HASONEVALUE(dCliente[Codigo]) && Atual > 0 && Atual >= Corte, Atual)""", REAL, "1 Receita")
medida("Faturas em atraso, 10 maiores", "IF(NOT ISBLANK([Em atraso, 10 maiores]), [Faturas em atraso])", '#,0', "1 Receita")

medida("Registros recebidos", "SUM(fLotes[Recebidos])", '#,0', "2 Qualidade")
medida("Registros válidos", "SUM(fLotes[Validos])", '#,0', "2 Qualidade")
medida("Células corrigidas", "SUM(fLotes[Corrigidas])", '#,0', "2 Qualidade")
medida("Duplicados separados", "SUM(fLotes[Duplicados])", '#,0', "2 Qualidade")
medida("Faturas carregadas", "SUM(fLotes[Carregados])", '#,0', "2 Qualidade")
medida("Retidas para conferência", "[Registros recebidos] - [Duplicados separados] - [Faturas carregadas]", '#,0', "2 Qualidade")
medida("Qualidade %", "DIVIDE([Registros válidos], [Registros recebidos])", PCT, "2 Qualidade", "Registros sem nenhuma inconsistência na chegada do arquivo.")
medida("Inconsistências", "SUM(fInconsistencias[Quantidade])", '#,0', "2 Qualidade")

# --- SVG ---
FONTE = "Segoe UI, sans-serif"
ESTILO = ("text{font-family:Segoe UI,sans-serif;fill:#202B33}.a{fill:#56626A}.s{font-weight:600}.n{fill:#172B3A;font-weight:600}"
          "@keyframes ap{from{opacity:0;transform:translateY(8px)}}.e{animation:ap .7s cubic-bezier(.2,.8,.2,1) both}"
          "@keyframes tr{from{stroke-dashoffset:1}}"
          "@media (prefers-reduced-motion:reduce){*{animation:none !important}}")


def svg(w, h, corpo, estilo=""):
    """Envolve uma expressão DAX que devolve o miolo do SVG."""
    return f'''VAR Corpo =
{recua(corpo, 1)}
VAR Svg =
    "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 {w} {h}'><style>{ESTILO}{estilo}</style>" & Corpo & "</svg>"
RETURN
    "data:image/svg+xml;utf8," & SUBSTITUTE(SUBSTITUTE(Svg, "%", "%25"), "#", "%23")'''


def moeda(v):
    return (f'(IF(ABS({v}) < 1000, "R$ " & FORMAT({v} + 0, "0", "pt-BR"), IF(ABS({v}) >= 1000000, "R$ " & FORMAT(DIVIDE({v}, 1000000), "0.00", "pt-BR") & " mi", '
            f'"R$ " & FORMAT(DIVIDE({v}, 1000), "0.0", "pt-BR") & " mil")))')


def kpi(nome, base, total, mensal, sobe_ruim=False, pontos=False):
    """Indicador com o valor do período, o último mês e a linha dos 12 meses."""
    delta = ("FORMAT((Atual - Anterior) * 100, \"+0.0;-0.0;0.0\", \"pt-BR\") & \" p.p. sobre \"" if pontos
             else "FORMAT(DIVIDE(Atual - Anterior, Anterior) * 100, \"+0.0;-0.0;0.0\", \"pt-BR\") & \"% sobre \"")
    ruim = "Atual > Anterior" if sobe_ruim else "Atual < Anterior"
    dax = f'''
VAR Total = [{base}]
VAR UltimoMes = MAXX(FILTER(VALUES(dMes[Mes]), NOT ISBLANK([Faturamento])), dMes[Mes])
VAR Serie = ADDCOLUMNS(SUMMARIZE(ALL(dMes), dMes[Mes], dMes[Ordem]), "@v", VAR M = dMes[Mes] RETURN CALCULATE([{base}], ALL(dMes), dMes[Mes] = M))
VAR Menor = MINX(Serie, [@v])
VAR Maior = MAXX(Serie, [@v])
VAR Pontos = ADDCOLUMNS(Serie, "@x", 204 + (dMes[Ordem] - 1) * 9.6, "@y", 66 - 34 * DIVIDE([@v] - Menor, Maior - Menor, 0.5))
VAR Linha = CONCATENATEX(Pontos, FORMAT([@x], "0.0", "en-US") & "," & FORMAT([@y], "0.0", "en-US"), " ", dMes[Ordem], ASC)
VAR Px = FORMAT(MAXX(FILTER(Pontos, dMes[Mes] = UltimoMes), [@x]), "0.0", "en-US")
VAR Py = FORMAT(MAXX(FILTER(Pontos, dMes[Mes] = UltimoMes), [@y]), "0.0", "en-US")
VAR Atual = MAXX(FILTER(Serie, dMes[Mes] = UltimoMes), [@v])
VAR Anterior = MAXX(FILTER(Serie, dMes[Mes] = EDATE(UltimoMes, -1)), [@v])
VAR Rotulo = FORMAT(UltimoMes, "mmm/yy", "pt-BR")
VAR RotuloAnterior = FORMAT(EDATE(UltimoMes, -1), "mmm/yy", "pt-BR")
VAR Comparacao = IF(ISBLANK(Anterior), "sem mês anterior para comparar", {delta} & RotuloAnterior)
VAR Cor = IF(NOT ISBLANK(Anterior) && {ruim}, "#8A6430", "#14756F")
''' + svg(332, 112, f'''"<text class='a' x='20' y='30' font-size='13'>{nome}</text>" &
"<text class='n e' x='20' y='66' font-size='28' letter-spacing='-.6'>" & {total} & "</text>" &
"<text class='a e' style='animation-delay:.15s' x='20' y='94' font-size='12'>" & Rotulo & ": <tspan class='s' style='fill:#202B33'>" & {mensal} & "</tspan> <tspan class='s' style='fill:" & Cor & "'>" & Comparacao & "</tspan></text>" &
"<polygon class='f' points='204,74 " & Linha & " 309.6,74' fill='#14756F' opacity='.09'/>" &
"<polyline pathLength='1' class='l' points='" & Linha & "' fill='none' stroke='#14756F' stroke-width='2' stroke-linejoin='round' stroke-linecap='round'/>" &
"<circle class='p' cx='" & Px & "' cy='" & Py & "' r='4' fill='#B98638' stroke='#fff' stroke-width='2'/>"''',
        ".l{stroke-dasharray:1;animation:tr 1.5s cubic-bezier(.4,0,.2,1) both}"
        "@keyframes ve{from{opacity:0}}.f{animation:ve .8s 1s both}.p{animation:ve .3s 1.35s both}")
    medida(f"SVG {nome}", dax, None, "3 Visuais", None, True)


kpi("Faturamento", "Faturamento", moeda("Total"), moeda("Atual"))
kpi("Inadimplência", "Inadimplência %", 'FORMAT(Total * 100, "0.0", "pt-BR") & "%"',
    'FORMAT(Atual * 100, "0.0", "pt-BR") & "%"', sobe_ruim=True, pontos=True)
kpi("Consumo", "Consumo m³", 'FORMAT(Total, "#,0", "pt-BR") & " m³"', 'FORMAT(Atual, "#,0", "pt-BR") & " m³"')
kpi("Ticket médio", "Ticket médio", '"R$ " & FORMAT(Total, "#,0.00", "pt-BR")', '"R$ " & FORMAT(Atual, "#,0.00", "pt-BR")')

ONDA = "M-360,0 q45,-9 90,0 t90,0 t90,0 t90,0 t90,0 t90,0 v220 h-540 z"

medida("SVG Marca", svg(330, 56, f'''"<defs><clipPath id='c'><circle cx='28' cy='28' r='22'/></clipPath></defs>" &
"<circle cx='28' cy='28' r='22' fill='#DCE8E5'/><g clip-path='url(#c)'><g class='o2'><path transform='translate(0,27) scale(.5,.6)' d='{ONDA}' fill='#6FB1D0'/></g><g class='o1'><path transform='translate(0,32) scale(.5,.6)' d='{ONDA}' fill='#14756F'/></g></g>" &
"<text class='n' x='64' y='27' font-size='20' letter-spacing='-.4'>HidroGestão</text><text class='a' x='64' y='46' font-size='12.5'>Painel comercial, dez/25 a nov/26</text>"''',
    "@keyframes on{to{transform:translateX(90px)}}.o1{animation:on 4.5s linear infinite}.o2{animation:on 7s linear infinite}"),
    None, "3 Visuais", None, True)

linhas = "".join(f'''
"<g class='e' style='animation-delay:{.5 + i * .12:.2f}s'><rect x='232' y='{150 + i * 36}' width='10' height='10' rx='2' fill='{cor}'/><text class='a' x='250' y='{159 + i * 36}' font-size='13'>{rot}</text><text class='s' x='416' y='{159 + i * 36}' font-size='13' text-anchor='end'>" & {moeda(f"[{med}]")} & "</text></g>" &'''
                 for i, (rot, med, cor) in enumerate((("Recebido", "Recebido", "#14756F"), ("Em aberto", "Em aberto", "#6FB1D0"), ("Em atraso", "Em atraso", "#B98638"))))
medida("SVG Reservatório", f'''
VAR Parte = [Arrecadação %]
VAR Topo = FORMAT(238 - 176 * Parte, "0.0", "en-US")
''' + svg(440, 276, f'''"<defs><clipPath id='t'><rect x='24' y='62' width='180' height='190' rx='14'/></clipPath></defs>" &
"<text class='n' x='24' y='34' font-size='15'>Quanto do faturado já entrou</text>" &
"<rect x='24' y='62' width='180' height='190' rx='14' fill='#EEF3F1'/>" &
"<g clip-path='url(#t)'><g class='sobe'><g transform='translate(60," & Topo & ")'><g class='o2'><path d='{ONDA}' fill='#6FB1D0'/></g><g transform='translate(0,9)'><g class='o1'><path d='{ONDA}' fill='#14756F'/></g></g></g></g></g>" &
"<g stroke='#fff' stroke-opacity='.55'><path d='M190,106h14M194,150h10M190,194h14'/></g>" &
"<rect x='24' y='62' width='180' height='190' rx='14' fill='none' stroke='#C9D3CF' stroke-width='1.5'/>" &
"<text class='n e' style='animation-delay:.35s' x='232' y='104' font-size='40' letter-spacing='-1.2'>" & FORMAT(Parte * 100, "0.0", "pt-BR") & "%</text>" &
"<text class='a e' style='animation-delay:.4s' x='232' y='126' font-size='13'>recebido no período</text>" &{linhas}
"<path d='M232,247h184' stroke='#E4E8E4'/>"''',
    "@keyframes on{to{transform:translateX(180px)}}.o1{animation:on 5s linear infinite}.o2{animation:on 8s linear infinite}"
    "@keyframes so{from{transform:translateY(190px)}}.sobe{animation:so 1.8s cubic-bezier(.2,.7,.2,1) both}"),
    None, "3 Visuais", None, True)

# Sankey: região -> situação. Altura útil de 190, com 8 px entre blocos.
medida("SVG Caminho da receita", '''
VAR Total = [Faturamento]
VAR Escala = DIVIDE(128, Total)
VAR Situacoes = DATATABLE("@s", STRING, "@os", INTEGER, "@cor", STRING, {{"Pago", 1, "#14756F"}, {"Em aberto", 2, "#6FB1D0"}, {"Em atraso", 3, "#B98638"}})
VAR Regioes = FILTER(ADDCOLUMNS(VALUES(dRegiao[Regiao]), "@tr", [Faturamento]), [@tr] > 0)
VAR RegioesOrdem = ADDCOLUMNS(Regioes, "@or", RANKX(Regioes, [@tr],, DESC, DENSE))
VAR Fluxos =
    ADDCOLUMNS(
        CROSSJOIN(RegioesOrdem, Situacoes),
        "@v", VAR S = [@s] RETURN CALCULATE([Faturamento], KEEPFILTERS(fFaturas[Situacao] = S)) + 0
    )
VAR Pos =
    ADDCOLUMNS(
        Fluxos,
        "@y0",
            VAR R = [@or] VAR O = [@os]
            RETURN 60 + (R - 1) * 17 + Escala * (SUMX(FILTER(Fluxos, [@or] < R), [@v]) + SUMX(FILTER(Fluxos, [@or] = R && [@os] < O), [@v]) + [@v] / 2),
        "@y1",
            VAR R = [@or] VAR O = [@os]
            RETURN 58 + (O - 1) * 30 + Escala * (SUMX(FILTER(Fluxos, [@os] < O), [@v]) + SUMX(FILTER(Fluxos, [@os] = O && [@or] < R), [@v]) + [@v] / 2)
    )
VAR Caminhos =
    CONCATENATEX(
        FILTER(Pos, [@v] > 0),
        VAR D = "M138," & FORMAT([@y0], "0.0", "en-US") & " C300," & FORMAT([@y0], "0.0", "en-US") & " 320," & FORMAT([@y1], "0.0", "en-US") & " 482," & FORMAT([@y1], "0.0", "en-US")
        VAR G = MAX(1.2, [@v] * Escala)
        RETURN
            "<path d='" & D & "' stroke='" & [@cor] & "' stroke-opacity='.3' stroke-width='" & FORMAT(G, "0.0", "en-US") & "'/>" &
            "<path class='g' d='" & D & "' stroke='" & IF(G > 8, "#FFFFFF", [@cor]) & "' stroke-opacity='.8' stroke-width='" & IF(G > 8, "2", "1.4") & "'/>",
        "", [@os], DESC, [@or], ASC
    )
VAR Esquerda =
    CONCATENATEX(
        RegioesOrdem,
        VAR R = [@or] VAR Reg = dRegiao[Regiao]
        VAR Y = 60 + (R - 1) * 17 + Escala * SUMX(FILTER(RegioesOrdem, [@or] < R), [@tr])
        VAR H = Escala * [@tr]
        RETURN
            "<rect x='132' y='" & FORMAT(Y, "0.0", "en-US") & "' width='6' height='" & FORMAT(H, "0.0", "en-US") & "' rx='2' fill='#172B3A'/>" &
            "<text class='s' x='24' y='" & FORMAT(Y + H / 2 + 4.5, "0.0", "en-US") & "' font-size='13'>" & Reg & "</text>" &
            "<text class='a' x='122' y='" & FORMAT(Y + H / 2 + 4.5, "0.0", "en-US") & "' font-size='12' text-anchor='end'>" & FORMAT(DIVIDE([@tr], Total) * 100, "0", "pt-BR") & "%</text>",
        "", [@or], ASC
    )
VAR Direita =
    CONCATENATEX(
        Situacoes,
        VAR O = [@os]
        VAR T = SUMX(FILTER(Fluxos, [@os] = O), [@v])
        VAR Y = 58 + (O - 1) * 30 + Escala * SUMX(FILTER(Fluxos, [@os] < O), [@v])
        VAR H = MAX(2, Escala * T)
        RETURN
            "<rect x='482' y='" & FORMAT(Y, "0.0", "en-US") & "' width='6' height='" & FORMAT(H, "0.0", "en-US") & "' rx='2' fill='" & [@cor] & "'/>" &
            "<text class='s' x='500' y='" & FORMAT(Y + H / 2 - 2, "0.0", "en-US") & "' font-size='13'>" & IF([@s] = "Pago", "Recebido", [@s]) & "</text>" &
            "<text class='a' x='500' y='" & FORMAT(Y + H / 2 + 14, "0.0", "en-US") & "' font-size='12'>" & ''' + moeda("T") + ''' & ", " & FORMAT(DIVIDE(T, Total) * 100, "0.0", "pt-BR") & "%</text>",
        "", [@os], ASC
    )
''' + svg(680, 274, '''"<text class='n' x='24' y='34' font-size='15'>O caminho da receita, da região ao caixa</text>" &
"<g fill='none' class='ab'>" & Caminhos & "</g><g class='e'>" & Esquerda & "</g><g class='e' style='animation-delay:.5s'>" & Direita & "</g>"''',
    "@keyframes fl{to{stroke-dashoffset:-120}}.g{stroke-dasharray:34 86;stroke-linecap:round;animation:fl 4.2s linear infinite}"
    "@keyframes ab{from{clip-path:inset(0 100% 0 0)}to{clip-path:inset(0 0 0 0)}}.ab{animation:ab 1.4s cubic-bezier(.4,0,.2,1) both}"),
    None, "3 Visuais", None, True)

medida("SVG Mapa de risco", '''
VAR Categorias = DATATABLE("@c", STRING, "@oc", INTEGER, {{"Residencial", 1}, {"Comercial", 2}, {"Industrial", 3}, {"Pública", 4}})
VAR Regioes = VALUES(dRegiao[Regiao])
VAR RegioesOrdem = ADDCOLUMNS(Regioes, "@or", RANKX(Regioes, [Inadimplência %],, DESC, DENSE))
VAR Celulas = ADDCOLUMNS(CROSSJOIN(RegioesOrdem, Categorias), "@v", VAR C = [@c] RETURN CALCULATE([Inadimplência %], KEEPFILTERS(dCliente[Categoria] = C)))
VAR Maior = MAXX(Celulas, [@v])
VAR Colunas = CONCATENATEX(Categorias, "<text class='a' x='" & 100 + ([@oc] - 1) * 136 + 66 & "' y='66' font-size='12.5' text-anchor='middle'>" & [@c] & "</text>", "")
VAR Linhas = CONCATENATEX(RegioesOrdem, "<text class='s' x='24' y='" & 78 + ([@or] - 1) * 36 + 21 & "' font-size='13'>" & dRegiao[Regiao] & "</text>", "")
VAR Quadros =
    CONCATENATEX(
        Celulas,
        VAR I = DIVIDE([@v], Maior, 0)
        VAR X = 100 + ([@oc] - 1) * 136
        VAR Y = 78 + ([@or] - 1) * 36
        RETURN
            "<g class='e' style='animation-delay:" & FORMAT(0.05 * ([@or] + [@oc]), "0.00", "en-US") & "s'>" &
            "<rect x='" & X & "' y='" & Y & "' width='132' height='32' rx='5' fill='#8A6430' fill-opacity='" & FORMAT(0.06 + 0.86 * I, "0.00", "en-US") & "'/>" &
            "<text class='s' x='" & X + 66 & "' y='" & Y + 21 & "' font-size='13' text-anchor='middle' style='fill:" & IF(I > 0.8, "#FFFFFF", "#202B33") & "'>" & IF(ISBLANK([@v]), "sem faturas", IF([@v] = 0, "sem atraso", FORMAT([@v] * 100, "0.0", "pt-BR") & "%")) & "</text></g>",
        ""
    )
''' + svg(680, 270, '''"<text class='n' x='24' y='34' font-size='15'>Onde está o atraso: região e categoria</text>" & Colunas & Linhas & Quadros'''),
    None, "3 Visuais", None, True)

medida("SVG Leitura da inadimplência", '''
VAR Regioes = ADDCOLUMNS(VALUES(dRegiao[Regiao]), "@p", [Inadimplência %], "@v", [Em atraso])
VAR Pior = MAXX(TOPN(1, Regioes, [@p], DESC), dRegiao[Regiao])
VAR PiorP = MAXX(Regioes, [@p])
VAR Melhor = MAXX(TOPN(1, Regioes, [@p], ASC), dRegiao[Regiao])
VAR MelhorP = MINX(Regioes, [@p])
VAR Frase1 = IF(PiorP = 0, "Tudo em dia nas regiões selecionadas.", IF(COUNTROWS(Regioes) > 1, Pior & " tem a maior taxa: " & FORMAT(PiorP * 100, "0.0", "pt-BR") & "%.", "A taxa no " & Pior & " é de " & FORMAT(PiorP * 100, "0.0", "pt-BR") & "%."))
VAR Frase2 = IF(COUNTROWS(Regioes) > 1 && PiorP > 0, Melhor & " tem a menor, com " & FORMAT(MelhorP * 100, "0.0", "pt-BR") & "%.", "")
VAR N = [Faturas em atraso]
VAR Titulo = IF(N = 0, "Nenhuma fatura em atraso no período", ''' + moeda("[Em atraso]") + ''' & " em atraso, em " & FORMAT(N, "#,0", "pt-BR") & IF(N = 1, " fatura", " faturas"))
''' + svg(1376, 84, '''"<text class='n e' x='24' y='50' font-size='26' letter-spacing='-.5'>" & Titulo & "</text>" &
"<text class='e' style='animation-delay:.2s' x='1352' y='38' font-size='14' text-anchor='end'>" & Frase1 & "</text><text class='a e' style='animation-delay:.3s' x='1352' y='60' font-size='14' text-anchor='end'>" & Frase2 & "</text>"'''),
    None, "3 Visuais", None, True)

medida("SVG Barra do cliente", '''
VAR V = [Em atraso, 10 maiores]
VAR M = CALCULATE(MAXX(VALUES(dCliente[Codigo]), [Em atraso]), ALLSELECTED())
VAR L = FORMAT(DIVIDE(V, M) * 270, "0.0", "en-US")
RETURN
IF(NOT ISBLANK(V),
    "data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 280 20'><style>@keyframes b{from{transform:scaleX(0)}}rect{animation:b 1s cubic-bezier(.2,.8,.2,1) both}</style><rect y='5' width='" & L & "' height='10' rx='3' fill='%23B98638'/></svg>")''',
    None, "3 Visuais", None, True)

etapas = (("Recebidos", "Registros recebidos", "linhas nos arquivos"), ("Corrigidas", "Células corrigidas", "células padronizadas"),
          ("Separados", "Duplicados separados", "registros repetidos"), ("Retidas", "Retidas para conferência", "dependem de decisão"),
          ("No painel", "Faturas carregadas", "faturas confiáveis"))
blocos = ""
for i, (rot, med, nota) in enumerate(etapas):
    cx = 128 + i * 280
    cor = "#14756F" if i in (0, 4) else "#B98638" if i in (2, 3) else "#6FB1D0"
    blocos += f'''
"<g class='e' style='animation-delay:{.15 * i:.2f}s'><circle cx='{cx}' cy='76' r='9' fill='#fff' stroke='{cor}' stroke-width='4'/><text class='n' x='{cx}' y='126' font-size='28' text-anchor='middle' letter-spacing='-.6'>" & FORMAT([{med}], "#,0", "pt-BR") & "</text><text class='s' x='{cx}' y='148' font-size='13' text-anchor='middle'>{rot}</text><text class='a' x='{cx}' y='166' font-size='12' text-anchor='middle'>{nota}</text></g>" &'''
medida("SVG Tratamento", svg(1376, 190, f'''"<text class='n' x='24' y='34' font-size='15'>Do arquivo bruto ao painel, com o DataFlow</text>" &
"<path d='M128,76H1248' stroke='#DCE8E5' stroke-width='10' stroke-linecap='round'/><path class='g' d='M128,76H1248' stroke='#14756F' stroke-width='3' stroke-linecap='round'/>" &{blocos}
""''', "@keyframes fl{to{stroke-dashoffset:-60}}.g{stroke-dasharray:18 42;animation:fl 2.4s linear infinite}"),
    None, "3 Visuais", None, True)


def main(pasta_dados):
    if SM.exists():
        shutil.rmtree(SM)
    grava(SM / "definition.pbism", json.dumps({"version": "4.2", "settings": {}}, indent=2))
    grava(SM / "definition" / "database.tmdl", "database\n\tcompatibilityLevel: 1600\n")
    tabs = ["Medidas", "dMes", "dRegiao", "dCliente", "fFaturas", "fMetas", "fLotes", "fInconsistencias"]
    grava(SM / "definition" / "model.tmdl", "model Model\n\tculture: pt-BR\n\tdefaultPowerBIDataSourceVersion: powerBI_V3\n\tsourceQueryCulture: pt-BR\n\n"
          "annotation __PBI_TimeIntelligenceEnabled = 0\n\n" + "\n".join(f"ref table {t}" for t in tabs) + "\n")
    grava(SM / "definition" / "expressions.tmdl",
          f'expression PastaDados = "{pasta_dados}" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]\n')
    rel = [("fFaturas", "Mes", "dMes", "Mes"), ("fFaturas", "Codigo", "dCliente", "Codigo"), ("dCliente", "Regiao", "dRegiao", "Regiao"),
           ("fMetas", "Mes", "dMes", "Mes"), ("fMetas", "Regiao", "dRegiao", "Regiao"), ("fLotes", "Mes", "dMes", "Mes"),
           ("fInconsistencias", "Mes", "dMes", "Mes")]
    grava(SM / "definition" / "relationships.tmdl", "\n".join(
        f"relationship {a}_{c}\n\tfromColumn: {a}.{b}\n\ttoColumn: {c}.{d}\n" for a, b, c, d in rel))

    data, num, txt, inteiro = "type date", "type number", "type text", "Int64.Type"
    D = "dd/mm/yyyy"
    tabela("dMes", [coluna("Mes", "dateTime", fmt=D, oculta=True), coluna("Mês", "string", ordem="Ordem"), coluna("Ordem", "int64", oculta=True)], '''let
    Meses = List.Transform({0..11}, each Date.AddMonths(#date(2025, 12, 1), _)),
    Tabela = Table.FromList(Meses, Splitter.SplitByNothing(), type table [Mes = date]),
    Rotulo = Table.AddColumn(Tabela, "Mês", each Date.ToText([Mes], "MMM/yy", "pt-BR"), type text),
    Ordem = Table.AddIndexColumn(Rotulo, "Ordem", 1, 1, Int64.Type)
in
    Ordem''')
    tabela("dRegiao", [coluna("Regiao", "string")], '#table(type table [Regiao = text], {{"Norte"}, {"Sul"}, {"Leste"}, {"Oeste"}, {"Centro"}})')
    tabela("dCliente", [coluna("Codigo", "string"), coluna("Cliente", "string"), coluna("Regiao", "string", oculta=True), coluna("Categoria", "string"), coluna("Cadastro", "dateTime", fmt=D)],
           csv_m("clientes.csv", [("Codigo", txt), ("Cliente", txt), ("Regiao", txt), ("Categoria", txt), ("Cadastro", data)]))
    tabela("fFaturas", [coluna("Mes", "dateTime", fmt=D, oculta=True), coluna("Codigo", "string", oculta=True), coluna("Consumo", "double", oculta=True, soma="sum"), coluna("Valor", "double", oculta=True, soma="sum"), coluna("Situacao", "string")],
           csv_m("faturas.csv", [("Mes", data), ("Codigo", txt), ("Consumo", num), ("Valor", num), ("Situacao", txt)]))
    tabela("fMetas", [coluna("Mes", "dateTime", fmt=D, oculta=True), coluna("Regiao", "string", oculta=True), coluna("Meta", "double", oculta=True, soma="sum")],
           csv_m("metas.csv", [("Mes", data), ("Regiao", txt), ("Meta", num)]))
    campos = ["Recebidos", "Validos", "Corrigidas", "Duplicados", "Carregados"]
    tabela("fLotes", [coluna("Mes", "dateTime", fmt=D, oculta=True)] + [coluna(c, "int64", oculta=True, soma="sum") for c in campos],
           csv_m("lotes.csv", [("Mes", data)] + [(c, inteiro) for c in campos]))
    tabela("fInconsistencias", [coluna("Mes", "dateTime", fmt=D, oculta=True), coluna("Tipo", "string"), coluna("Quantidade", "int64", oculta=True, soma="sum")],
           csv_m("inconsistencias.csv", [("Mes", data), ("Tipo", txt), ("Quantidade", inteiro)]))

    s = "table Medidas\n\n"
    for nome, dax, fmt, pasta, desc, url in MEDIDAS:
        if desc:
            s += f"\t/// {desc}\n"
        s += f"\tmeasure '{nome}' = ```\n{recua(dax, 3)}\n\t\t\t```\n"
        if fmt:
            s += f"\t\tformatString: {fmt}\n"
        if pasta:
            s += f"\t\tdisplayFolder: {pasta}\n"
        if url:
            s += "\t\tdataCategory: ImageUrl\n"
        s += "\n"
    s += ("\tcolumn Nota\n\t\tdataType: string\n\t\tisHidden\n\t\tsummarizeBy: none\n\t\tsourceColumn: Nota\n\n"
          "\tpartition Medidas = m\n\t\tmode: import\n\t\tsource = #table(type table [Nota = text], {})\n")
    grava(SM / "definition" / "tables" / "Medidas.tmdl", s)

