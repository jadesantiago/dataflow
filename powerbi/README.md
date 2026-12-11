# HidroGestão: painel comercial no Power BI

Painel de uma empresa de saneamento fictícia. O DataFlow confere e trata os arquivos mensais de faturamento, e este painel mostra o resultado.

![Visão geral](imagens/visao-geral.jpg)

## Como abrir

Abra `HidroGestao.pbix` no Power BI Desktop. Os dados já estão dentro do arquivo.

Para usar o botão **Atualizar**, aponte o parâmetro `PastaDados` para a pasta `dados` deste projeto: **Página Inicial > Transformar dados > Editar parâmetros**.

Para trocar de página pelo menu do painel dentro do Desktop, use Ctrl + clique. No Power BI publicado, basta clicar.

## Páginas

- **Visão geral:** faturamento, inadimplência, consumo e ticket médio, com a evolução de 12 meses, a meta e o caminho da receita de cada região até o caixa.
- **Inadimplência:** taxa por região e categoria, evolução mensal e os dez clientes com maior valor em atraso.
- **Qualidade:** o que chegou nos arquivos, o que o DataFlow corrigiu, separou ou reteve, e o que entrou no painel.

![Inadimplência](imagens/inadimplencia.jpg)

![Qualidade](imagens/qualidade.jpg)

## Como foi feito

- **Dados:** 12 meses de faturas fictícias, de dezembro de 2025 a novembro de 2026. `gerar_dados.py` cria os arquivos com erros e passa cada um pelo motor do DataFlow. São 13.904 registros recebidos e 13.266 faturas no painel.
- **Modelo:** esquema estrela, com mês, região e cliente como dimensões, e faturas, metas, lotes e inconsistências como fatos.
- **Visuais animados:** medidas DAX que devolvem SVG com CSS, exibidas no visual de imagem nativo. Não há visual de terceiros.
- **Visuais nativos:** os demais gráficos mantêm dica de tela e filtro cruzado.

A meta existe por mês e região. Por isso, a linha de meta some quando o filtro é por categoria.

## Recriar o projeto

```powershell
python powerbi/gerar_dados.py painel/dados
python powerbi/relatorio.py painel
```

O segundo comando gera `painel/HidroGestao.pbip`, que abre no Power BI Desktop. Clique em **Atualizar agora** para carregar os dados.
