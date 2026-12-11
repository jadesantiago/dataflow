"""Gera o projeto do Power BI (modelo e relatório).

Uso: python relatorio.py <pasta>, com os CSVs em <pasta>/dados.
"""
import json
import shutil

from modelo import RAIZ, SM, grava, main as gera_modelo

RP = RAIZ / "HidroGestao.Report"
ESQ = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/"
PETROLEO, AGUA, OURO, NAVY, TEXTO, APOIO, LINHA = "#14756F", "#6FB1D0", "#B98638", "#172B3A", "#202B33", "#56626A", "#D9DED9"


def lit(v):
    if isinstance(v, bool):
        v = "true" if v else "false"
    elif isinstance(v, (int, float)):
        v = f"{v}D"
    else:
        v = f"'{v}'"
    return {"expr": {"Literal": {"Value": v}}}


def cor(c):
    return {"solid": {"color": lit(c)}}


def obj(selector=None, **props):
    o = {"properties": {k: v if isinstance(v, dict) else lit(v) for k, v in props.items()}}
    if selector:
        o["selector"] = selector
    return o


def med(n):
    return {"Measure": {"Expression": {"SourceRef": {"Entity": "Medidas"}}, "Property": n}}


def col(t, c):
    return {"Column": {"Expression": {"SourceRef": {"Entity": t}}, "Property": c}}


def proj(campo, titulo=None):
    k = next(iter(campo))
    e, p = campo[k]["Expression"]["SourceRef"]["Entity"], campo[k]["Property"]
    d = {"field": campo, "queryRef": f"{e}.{p}", "nativeQueryRef": p}
    if titulo:
        d["displayName"] = titulo
    return d


class Pagina:
    def __init__(self, nome, titulo):
        self.nome, self.n = nome, 0
        self.dir = RP / "definition" / "pages" / nome
        grava(self.dir / "page.json", json.dumps({
            "$schema": ESQ + "page/1.0.0/schema.json", "name": nome, "displayName": titulo, "displayOption": "FitToPage",
            "height": 810, "width": 1440,
            "objects": {"background": [obj(color=cor("#F5F3EE"), transparency=0)], "outspace": [obj(color=cor("#F5F3EE"), transparency=0)]},
        }, indent=2, ensure_ascii=False))

    def visual(self, nome, tipo, x, y, w, h, papeis=None, objetos=None, moldura=None, ordem=None, sync=None):
        self.n += 1
        v = {"visualType": tipo}
        if papeis:
            q = {"queryState": {r: {"projections": ps} for r, ps in papeis.items()}}
            if ordem:
                q["sortDefinition"] = {"sort": [{"field": ordem[0], "direction": ordem[1]}], "isDefaultSort": False}
            v["query"] = q
        if objetos:
            v["objects"] = objetos
        if moldura:
            v["visualContainerObjects"] = moldura
        if sync:
            v["syncGroup"] = {"groupName": sync, "fieldChanges": True, "filterChanges": True}
        v["drillFilterOtherVisuals"] = True
        grava(self.dir / "visuals" / nome / "visual.json", json.dumps({
            "$schema": ESQ + "visualContainer/1.8.0/schema.json", "name": nome,
            "position": {"x": x, "y": y, "z": self.n * 1000, "height": h, "width": w, "tabOrder": self.n * 1000},
            "visual": v}, indent=2, ensure_ascii=False))

    def imagem(self, nome, medida, x, y, w, h, alt, painel=True):
        m = {"title": [obj(show=False)], "padding": [obj(top=0, bottom=0, left=0, right=0)], "general": [obj(altText=alt)]}
        if not painel:
            m |= {"background": [obj(show=False)], "border": [obj(show=False)]}
        self.visual(nome, "image", x, y, w, h, objetos={"image": [obj(
            sourceType="imageData", sourceField={"expr": med(medida)}, fit="Fit")]}, moldura=m)

    def cabecalho(self):
        self.imagem("marca", "SVG Marca", 32, 20, 330, 56, "HidroGestão, painel comercial", painel=False)
        estados = {"default": ("#F5F3EE", APOIO), "hover": ("#E6ECE9", NAVY), "press": ("#E6ECE9", NAVY), "selected": (NAVY, "#FFFFFF")}
        self.visual("menu", "pageNavigator", 392, 30, 456, 36, objetos={
            "fill": [obj(show=True)] + [obj({"id": e}, fillColor=cor(f), transparency=0) for e, (f, _) in estados.items()],
            "text": [obj(show=True)] + [obj({"id": e}, fontColor=cor(t), fontSize=11, fontFamily="Segoe UI Semibold") for e, (_, t) in estados.items()],
            "outline": [obj(show=False)] + [obj({"id": e}, show=False) for e in estados],
            "shape": [obj({"id": "default"}, tileShape="rectangleRounded", roundEdge=8)],
        }, moldura={"background": [obj(show=False)], "border": [obj(show=False)], "title": [obj(show=False)], "padding": [obj(top=0, bottom=0, left=0, right=0)]})
        for i, (n, t, c, rot) in enumerate((("f_mes", "dMes", "Mês", "Mês"), ("f_regiao", "dRegiao", "Regiao", "Região"), ("f_categoria", "dCliente", "Categoria", "Categoria"))):
            if self.nome == "qualidade" and n != "f_mes":
                continue  # os lotes de importação existem por mês, não por região ou categoria
            x = (1248 if self.nome == "qualidade" else 896 + i * 176)
            self.visual(n, "slicer", x, 18, 160, 58, {"Values": [proj(col(t, c), rot)]}, {
                "data": [obj(mode="Dropdown")],
                "header": [obj(show=True, fontColor=cor(APOIO), textSize=9, text=rot)],
                "items": [obj(fontColor=cor(TEXTO), textSize=10, background=cor("#FFFFFF"))],
            }, {"background": [obj(show=False)], "border": [obj(show=False)], "title": [obj(show=False)], "padding": [obj(top=0, bottom=0, left=0, right=0)]}, sync=c)


def titulo(t, sub=None):
    m = {"title": [obj(show=True, text=t)]}
    if sub:
        m["subTitle"] = [obj(show=True, text=sub)]
    return m


EIXO_LIMPO = {"categoryAxis": [obj(showAxisTitle=False, labelColor=cor(APOIO), fontSize=9)]}
MES = proj(col("dMes", "Mês"))
ORDEM_MES = (col("dMes", "Mês"), "Ascending")
ROTULO = [obj(show=True, color=cor(TEXTO), fontSize=9)]


def barras(c, mil=False):
    rotulo = [obj(show=True, color=cor(TEXTO), fontSize=9, labelPosition="OutsideEnd", **({"labelDisplayUnits": 1000, "labelPrecision": 0} if mil else {}))]
    return EIXO_LIMPO | {"valueAxis": [obj(show=False, gridlineShow=False)], "labels": rotulo, "dataPoint": [obj(fill=cor(c))], "legend": [obj(show=False)]}


def main():
    gera_modelo(str(RAIZ / "dados"))
    if RP.exists():
        shutil.rmtree(RP)
    grava(RAIZ / "HidroGestao.pbip", json.dumps({
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/pbip/pbipProperties/1.0.0/schema.json", "version": "1.0",
        "artifacts": [{"report": {"path": "HidroGestao.Report"}}], "settings": {"enableAutoRecovery": True}}, indent=2))
    grava(RP / "definition.pbir", json.dumps({
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definitionProperties/2.0.0/schema.json", "version": "4.0",
        "datasetReference": {"byPath": {"path": "../HidroGestao.SemanticModel"}}}, indent=2))
    grava(RP / "definition" / "version.json", json.dumps({"$schema": ESQ + "versionMetadata/1.0.0/schema.json", "version": "2.0.0"}, indent=2))
    grava(RP / "definition" / "report.json", json.dumps({
        "$schema": ESQ + "report/1.0.0/schema.json", "layoutOptimization": "None",
        "themeCollection": {"customTheme": {"name": "HidroGestao.json", "reportVersionAtImport": "5.60", "type": "RegisteredResources"}},
        "resourcePackages": [{"name": "RegisteredResources", "type": "RegisteredResources",
                              "items": [{"name": "HidroGestao.json", "path": "HidroGestao.json", "type": "CustomTheme"}]}],
        "settings": {"useStylableVisualContainerHeader": True, "defaultDrillFilterOtherVisuals": True}}, indent=2))
    grava(RP / "StaticResources" / "RegisteredResources" / "HidroGestao.json", json.dumps({
        "name": "HidroGestao", "dataColors": [PETROLEO, AGUA, OURO, NAVY, "#8A6430", "#A9B7BD"],
        "background": "#FFFFFF", "foreground": TEXTO, "tableAccent": PETROLEO,
        "textClasses": {"label": {"fontFace": "Segoe UI", "fontSize": 9, "color": APOIO},
                        "title": {"fontFace": "Segoe UI Semibold", "fontSize": 11, "color": NAVY}},
        "visualStyles": {"*": {"*": {
            "background": [{"show": True, "color": {"solid": {"color": "#FFFFFF"}}, "transparency": 0}],
            "border": [{"show": True, "color": {"solid": {"color": LINHA}}, "radius": 8, "width": 1}],
            "title": [{"show": False, "fontFamily": "Segoe UI Semibold", "fontSize": 11, "fontColor": {"solid": {"color": NAVY}}, "titleWrap": False}],
            "subTitle": [{"fontFamily": "Segoe UI", "fontSize": 9, "fontColor": {"solid": {"color": APOIO}}}],
            "padding": [{"top": 14, "bottom": 12, "left": 18, "right": 18}],
            "visualHeader": [{"show": False}]}}}}, indent=2, ensure_ascii=False))
    grava(RP / "definition" / "pages" / "pages.json", json.dumps({
        "$schema": ESQ + "pagesMetadata/1.0.0/schema.json", "pageOrder": ["visao", "inadimplencia", "qualidade"], "activePageName": "visao"}, indent=2))

    p = Pagina("visao", "Visão geral")
    p.cabecalho()
    for i, n in enumerate(("Faturamento", "Inadimplência", "Consumo", "Ticket médio")):
        p.imagem(f"kpi{i + 1}", f"SVG {n}", 32 + i * 348, 92, 332, 112, f"{n}: valor do período, último mês e evolução em 12 meses")
    p.imagem("tanque", "SVG Reservatório", 32, 220, 440, 276, "Parte do faturamento já recebida, em aberto e em atraso")
    serie = lambda n: {"metadata": f"Medidas.{n}"}
    p.visual("mensal", "lineStackedColumnComboChart", 488, 220, 920, 276,
             {"Category": [MES], "Y": [proj(med("Recebido")), proj(med("Em aberto")), proj(med("Em atraso"))], "Y2": [proj(med("Meta de faturamento"), "Meta")]},
             EIXO_LIMPO | {
                 "valueAxis": [obj(showAxisTitle=False, labelColor=cor(APOIO), fontSize=9, gridlineColor=cor("#E8EBE7"), secShow=False, labelDisplayUnits=1000)],
                 "dataPoint": [obj(serie("Recebido"), fill=cor(PETROLEO)), obj(serie("Em aberto"), fill=cor(AGUA)), obj(serie("Em atraso"), fill=cor(OURO)), obj(serie("Meta de faturamento"), fill=cor(NAVY))],
                 "lineStyles": [obj(strokeWidth=2, lineStyle="dashed", showMarker=False)],
                 "legend": [obj(show=True, position="TopRight", showTitle=False, labelColor=cor(APOIO), fontSize=9)],
             }, titulo("Faturamento mensal e meta"), ORDEM_MES)
    p.imagem("caminho", "SVG Caminho da receita", 32, 512, 680, 274, "Fluxo do faturamento de cada região para recebido, em aberto e em atraso")
    p.visual("categorias", "clusteredBarChart", 728, 512, 332, 274, {"Category": [proj(col("dCliente", "Categoria"))], "Y": [proj(med("Faturamento"))]},
             barras(PETROLEO, True), titulo("Faturamento por categoria"), (med("Faturamento"), "Descending"))
    p.visual("regioes", "clusteredBarChart", 1076, 512, 332, 274, {"Category": [proj(col("dRegiao", "Regiao"))], "Y": [proj(med("Ticket médio"))]},
             barras(PETROLEO), titulo("Ticket médio por região"), (med("Ticket médio"), "Descending"))

    p = Pagina("inadimplencia", "Inadimplência")
    p.cabecalho()
    p.imagem("leitura", "SVG Leitura da inadimplência", 32, 92, 1376, 84, "Resumo do valor em atraso e das regiões com maior e menor taxa")
    p.imagem("mapa", "SVG Mapa de risco", 32, 192, 680, 270, "Taxa de inadimplência por região e categoria")
    linha = lambda c, n, zero=True: EIXO_LIMPO | {
        "valueAxis": [obj(**({"start": 0} if zero else {}), showAxisTitle=False, labelColor=cor(APOIO), fontSize=9, gridlineColor=cor("#E8EBE7"))],
        "dataPoint": [obj(defaultColor=cor(c)), obj(serie(n), fill=cor(c))], "lineStyles": [obj(strokeWidth=2, showMarker=True, markerSize=6)], "labels": ROTULO, "legend": [obj(show=False)]}
    p.visual("evolucao", "lineChart", 728, 192, 680, 270, {"Category": [MES], "Y": [proj(med("Inadimplência %"))]}, linha(OURO, "Inadimplência %"),
             titulo("Taxa de inadimplência por mês de faturamento", "Meses recentes tiveram menos tempo para cobrança."), ORDEM_MES)
    p.visual("clientes", "tableEx", 32, 478, 904, 308,
             {"Values": [proj(col("dCliente", "Codigo"), "Código"), proj(col("dCliente", "Cliente")), proj(col("dRegiao", "Regiao"), "Região"), proj(col("dCliente", "Categoria")),
                         proj(med("Faturas em atraso, 10 maiores"), "Faturas"), proj(med("Em atraso, 10 maiores"), "Valor em atraso"), proj(med("SVG Barra do cliente"), "Comparação")]},
             {"grid": [obj(gridVertical=False, gridHorizontal=True, gridHorizontalColor=cor("#EEF0EC"), rowPadding=1, imageHeight=20, imageWidth=280, outlineWeight=0)],
              "columnHeaders": [obj(fontColor=cor(APOIO), backColor=cor("#FFFFFF"), fontSize=9, outlineStyle=0)],
              "values": [obj(fontColorPrimary=cor(TEXTO), fontColorSecondary=cor(TEXTO), backColorPrimary=cor("#FFFFFF"), backColorSecondary=cor("#FFFFFF"), fontSize=9.5)],
              "total": [obj(totals=False)]},
             titulo("Dez clientes com maior valor em atraso"), (med("Em atraso, 10 maiores"), "Descending"))
    p.visual("atraso_regiao", "clusteredBarChart", 952, 478, 456, 308, {"Category": [proj(col("dRegiao", "Regiao"))], "Y": [proj(med("Em atraso"))]},
             barras(OURO, True), titulo("Valor em atraso por região"), (med("Em atraso"), "Descending"))

    p = Pagina("qualidade", "Qualidade")
    p.cabecalho()
    p.imagem("tratamento", "SVG Tratamento", 32, 92, 1376, 190, "Etapas do tratamento: recebidos, corrigidas, separados, retidas e carregadas")
    p.visual("qualidade_mes", "lineChart", 32, 298, 904, 236, {"Category": [MES], "Y": [proj(med("Qualidade %"))]}, linha(PETROLEO, "Qualidade %", False),
             titulo("Registros que chegaram sem nenhuma inconsistência"), ORDEM_MES)
    p.visual("erros_mes", "clusteredColumnChart", 32, 550, 904, 236, {"Category": [MES], "Y": [proj(med("Inconsistências"))]}, barras(OURO),
             titulo("Inconsistências por mês"), ORDEM_MES)
    p.visual("erros_tipo", "clusteredBarChart", 952, 298, 456, 488, {"Category": [proj(col("fInconsistencias", "Tipo"))], "Y": [proj(med("Inconsistências"))]},
             barras(OURO) | {"categoryAxis": [obj(showAxisTitle=False, labelColor=cor(APOIO), fontSize=9, maxMarginFactor=45)]}, titulo("Inconsistências por tipo"), (med("Inconsistências"), "Descending"))


main()
print(f"Projeto gerado em {RAIZ}")
