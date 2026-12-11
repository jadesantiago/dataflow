# DataFlow — Análise e Qualidade de Dados

Aplicação em Python que recebe planilhas Excel e CSV, localiza inconsistências e devolve uma versão
tratada, com registro de tudo o que mudou. A interface é em português. Instalado localmente, nenhum arquivo
sai do computador.

**Demonstração online:** <https://dataflow-jadesantiago.streamlit.app>

## O problema

Áreas administrativas recebem planilhas preenchidas por pessoas e sistemas diferentes. Conferir datas,
códigos, duplicidades e campos vazios manualmente toma tempo e deixa erros passarem. O DataFlow faz essa
conferência e mostra a linha e a coluna de cada problema.

## Como executar

Requer Python 3.11 ou mais recente. No PowerShell, dentro desta pasta:

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m streamlit run app.py --server.address localhost
```

No Linux ou macOS, troque `.venv\Scripts\python` por `.venv/bin/python`.

A opção `--server.address localhost` impede o acesso por outros computadores da rede.

O navegador abre em <http://localhost:8501>. Use **Carregar dados de demonstração** para conhecer o
sistema sem precisar de um arquivo.

## O que ele faz

| Página | Conteúdo |
| --- | --- |
| **Dashboard** | Registros analisados, registros válidos, inconsistências, qualidade e distribuição dos problemas |
| **Importação** | Envio do arquivo, escolha da aba e da linha do cabeçalho, prévia e regras da análise |
| **Resultados** | Tabela com linha, coluna, valor, descrição e sugestão, com filtros e consulta ao registro original |
| **Exportação** | Base analisada, lista de inconsistências e base tratada, em Excel |

### Inconsistências identificadas

| Tipo | Critério |
| --- | --- |
| Valor ausente | Célula vazia ou com marcadores como `N/A` e `-`, em coluna obrigatória |
| Registro duplicado | Linha idêntica a outra, ou repetição de um código que deveria ser único |
| Data inválida | Data inexistente, ano fora de 1900–2100, ou data futura em colunas como cadastro e nascimento |
| Valor negativo indevido | Número negativo em coluna que não admite negativos |
| Problema de formatação | Espaços extras, grafias diferentes, código fora do padrão, data ou número escrito de outra forma |
| Tipo de dado inconsistente | Texto em coluna numérica, número em coluna de nomes, colunas sem tipo predominante |

O tipo e o padrão de cada coluna são identificados pelo conteúdo. As regras que dependem do negócio
(código único, colunas sem negativos, colunas opcionais) são sugeridas e podem ser ajustadas antes da análise.

**Qualidade dos dados** é a divisão dos registros sem nenhuma inconsistência pelo total de registros.

### O que o tratamento altera

Só o que tem uma única leitura possível: espaços, grafia de categorias, caixa e separadores de códigos,
datas e números gravados como texto. Cada correção aparece na aba *Alterações*, com o valor original.

Valores ausentes, datas inválidas, negativos e números ambíguos ficam como estão e são indicados na coluna
*Pendências*. Nenhuma linha é apagada. Se você pedir, as repetições idênticas vão para uma aba separada.

## Dados de demonstração

A HidroGestão é uma empresa de saneamento fictícia. Os arquivos ficam em `dados_demo/`:

- `hidrogestao_faturamento.xlsx`, com as abas Novembro 2026 e Outubro 2026;
- `hidrogestao_setembro.csv`, separado por ponto e vírgula e com vírgula decimal.

Cada base tem 1.219 registros e 167 inconsistências inseridas de propósito: 65 de formatação, 44 valores
ausentes, 19 duplicidades, 14 negativos, 13 tipos inconsistentes e 12 datas inválidas. O valor da fatura é
calculado a partir da categoria e do consumo. Para gerar os arquivos de novo, com o mesmo conteúdo:

```powershell
.venv\Scripts\python scripts\gerar_demo.py
```

## Painel no Power BI

Depois do tratamento, os dados alimentam um painel comercial com três páginas: visão geral, inadimplência e
qualidade dos dados. O arquivo e a explicação estão em [`powerbi/`](powerbi/README.md).

[![Painel comercial da HidroGestão no Power BI](powerbi/imagens/visao-geral.jpg)](powerbi/README.md)

## Estrutura

```text
app.py              Ponto de entrada e menu lateral
motor/              Regras, sem dependência da interface
  leitura.py        Excel e CSV: codificação, separador, abas e cabeçalho
  valores.py        Interpretação de números, datas e textos
  perfil.py         Tipo e padrão de cada coluna
  analise.py        Identificação das inconsistências
  tratamento.py     Correções seguras e pendências
  exportacao.py     Geração das planilhas
interface/          Tema, componentes, gráficos e estado da sessão
paginas/            As quatro páginas
powerbi/            Painel, dados e scripts que o geram
scripts/            Gerador da base demonstrativa
tests/              Testes do motor e das páginas
```

## Testes

```powershell
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m pytest
```

Os testes comparam o resultado da análise com o gabarito da base demonstrativa: todas as inconsistências
inseridas precisam ser encontradas, e nenhuma outra.

## Limites

- Arquivos de até 50 MB (ajustável em `.streamlit/config.toml`). Planilhas `.xls` precisam ser salvas como `.xlsx`.
- Cada análise usa uma aba por vez. Com 100 mil linhas, a análise leva cerca de 10 s e a preparação dos arquivos Excel, menos de 1 min.
- Em planilhas com fórmulas, é lido o último resultado salvo pelo Excel. Macros não são executadas.
- Em uma versão publicada na internet, os arquivos enviados são processados no servidor de hospedagem. Use dados
  fictícios nela e a instalação local para dados reais.
- Os dados ficam na memória durante a sessão; ao recarregar a página, é preciso importar o arquivo de novo.

Fonte Inter distribuída sob a SIL Open Font License (`static/Inter-LICENSE.txt`).
