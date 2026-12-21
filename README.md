# Radar de crédito: empresas abertas

[![testes](https://github.com/RafaMedeiroz/radar-credito/actions/workflows/testes.yml/badge.svg)](https://github.com/RafaMedeiroz/radar-credito/actions/workflows/testes.yml)

Pipeline de dados e scorecard de risco de crédito que, todo ano, aponta quais empresas abertas brasileiras têm mais chance de pedir recuperação judicial nos 12 meses seguintes. Usa só dados públicos da CVM.

> Estudo técnico de risco de crédito, feito como projeto de portfólio de engenharia e ciência de dados. **Não é recomendação de compra ou venda de ações.**

## Em 30 segundos

| | |
|---|---|
| **Pergunta** | Quais empresas abertas um banco deve revisar primeiro porque o risco de crédito delas está subindo? |
| **Dados** | Balanços anuais (DFP), pareceres do auditor e comunicados (IPE) da CVM, de 2015 a 2026: 140 MB compactados e 11 milhões de linhas de balanço |
| **Engenharia** | Arquitetura em camadas (bronze → silver → gold) que guarda cada versão dos arquivos e monta o painel "como era em cada data", com testes que barram dado do futuro |
| **Ciência de dados** | Scorecard (faixas + WOE + regressão logística) comparado com 5 alternativas, em validação walk-forward de 2021 a 2025 |
| **Resultado** | A lista de risco alto (10% das empresas) antecipou **10 dos 21 pedidos de recuperação**, com cerca de **6 meses** de antecedência. Uma empresa do nível alto pede recuperação **10 vezes** mais que uma do nível baixo |
| **Produto** | Interface web (Streamlit) com a lista, o nível de risco e o motivo de cada ponto |

## Sumário

1. [A pergunta de negócio](#1-a-pergunta-de-negócio)
2. [Como cheguei a esta solução](#2-como-cheguei-a-esta-solução)
3. [Resultado](#3-resultado)
4. [Arquitetura de engenharia de dados](#4-arquitetura-de-engenharia-de-dados)
5. [Arquitetura de ciência de dados](#5-arquitetura-de-ciência-de-dados)
6. [Como rodar](#6-como-rodar)
7. [Limitações e próximos passos](#7-limitações-e-próximos-passos)
8. [Estrutura do repositório](#8-estrutura-do-repositório)

---

## 1. A pergunta de negócio

Um banco que empresta para empresas abertas, ou que compra debêntures delas, precisa perceber cedo quando o risco de uma delas sobe. Desde 2025, a **Resolução CMN 4.966** formaliza isso:

- Quando o risco de crédito aumenta de forma significativa, a operação passa para o **estágio 2**, e o banco provisiona a perda esperada para toda a vida do contrato (arts. 37 e 38).
- Um **pedido de recuperação judicial ou extrajudicial** é indício de ativo problemático, ou seja, **estágio 3** (art. 3º, § 2º, III).

A dor é de escala. São cerca de 600 empresas com balanço publicado por ano, e 332 delas têm debêntures ou notas comerciais. Ler todos os balanços com o mesmo cuidado, todo ano, não cabe na rotina de uma equipe de crédito.

**O que se pede, então:** uma lista ordenada por risco, em que o analista revisa primeiro as empresas do topo e entende por que cada uma está ali.

## 2. Como cheguei a esta solução

O projeto não começou como um radar de crédito. As decisões abaixo, inclusive as que deram errado, estão registradas em [`docs/`](docs/) e nos scripts de [`estudos/`](estudos/).

### 2.1 Primeira hipótese: radar de oscilação de ações (descartada)

A ideia inicial era ajudar uma gestora a decidir quais empresas da carteira revisar primeiro, prevendo quais ações iam oscilar muito no mês seguinte. Antes de construir, fiz um **teste de viabilidade com pré-registro**: escrevi a métrica e o critério de sucesso antes de rodar.

| Método (jan a nov de 2025) | Acerto nos 20% do topo |
|---|---|
| Sorteio | 20,3% |
| Volatilidade dos últimos 6 meses (referência simples) | 35,9% |
| Regressão logística | 36,6% (empate estatístico) |
| Rede neural com os títulos dos comunicados | 34,2% (perdeu) |

**Conclusão:** nenhum modelo superou a referência simples, de que "ação volátil continua volátil". Uma lista fixa, nunca atualizada, acertava 36,3%. O produto não se sustentava, e a ideia foi descartada ([`docs/historico/`](docs/historico/)).

**Lição:** validar a regra de negócio e testar contra uma referência simples antes de construir.

### 2.2 Reformulação: o que tem valor para um banco?

O teste deixou duas pistas:

- Em 2024, 139 de 709 empresas reapresentaram o balanço.
- 36 de 700 tiveram parecer do auditor com ressalva ou outra opinião modificada.

Sinais contábeis existem, e o lugar onde eles valem dinheiro é o **crédito**: perceber a piora antes do pedido de recuperação muda o estágio e a provisão. Além disso, o evento (o pedido de recuperação) é público, datado e tem base legal clara.

### 2.3 Definir o evento com rigor (o erro que quase passou)

Na primeira rodada, "pediu recuperação" era qualquer comunicado na categoria de recuperação. A rede neural acertou **60%**, um resultado bom demais.

A revisão mostrou o motivo: a lista contava documentos de rotina de processos antigos (aditivos, editais, relatórios mensais) e pedidos de terceiros, como uma controlada ou a Raízen no caso da Cosan. O texto do auditor já citava a recuperação em curso, e a rede só aprendia a reconhecer **quem já estava em crise**. Era um vazamento do alvo.

**Regra corrigida** ([`src/radar/eventos.py`](src/radar/eventos.py)): conta só o **primeiro sinal depois de 5 anos sem nenhum sinal**, com título que não seja de rotina. Fato relevante só vale se for confirmado. Chapter 11 só conta se for aprovado pela própria empresa: entram Gol e Azul, e sai a Avon, que era subsidiária. Com a regra corrigida, a rede neural caiu para 38%.

### 2.4 O dado do futuro escondido nos arquivos da CVM

A CVM publica só a **última versão** de cada balanço. Quando uma empresa revisa o balanço em junho, o número que era público em abril some do arquivo. Usar o número revisado seria usar informação que ninguém tinha na data da decisão.

Isso virou duas decisões de projeto:

- **Ciência de dados:** se a versão disponível foi entregue depois da data da decisão, os indicadores ficam ausentes. Em 2025, isso afeta 17 das 602 empresas.
- **Engenharia:** a camada **bronze** baixa os arquivos toda semana e guarda cada versão, sem sobrescrever. Daqui para frente, o "como era na data" fica preservado.

### 2.5 Qual modelo: por que um scorecard e não a rede neural

Comparei seis métodos na mesma lista de 10%, sempre treinando só com anos anteriores:

| Método | Pedidos antecipados (de 21) |
|---|---|
| Sorteio | 3 |
| Altman Z'' (fórmula clássica, sem treino) | 7 |
| Rede neural com texto (estudo anterior) | 8 |
| Regressão logística com indicadores de balanço | 9 |
| **Scorecard** | **10** |
| Gradient boosting | 10 |
| Regressão logística com balanço e auditor | 11 |

Com só 21 eventos, os quatro melhores **não se distinguem estatisticamente**: o intervalo de 95% da diferença inclui zero. Quando a precisão empata, ganha o critério do negócio. Um analista de crédito precisa justificar a decisão, e no scorecard cada ponto tem um motivo legível, por exemplo "dívidas e obrigações acima de 79,5% do ativo: +64 pontos".

O critério foi escrito antes do teste: o scorecard vira o produto se acertar pelo menos tanto quanto a regressão de balanço e no máximo 1 pedido a menos que a melhor. Ele atendeu ([`docs/scorecard-pre-registro.md`](docs/scorecard-pre-registro.md)).

**Mais um vazamento corrigido:** a primeira versão do scorecard acertou 57%. A tabela de pontos mostrou dois problemas:

- A faixa "valor ausente" dava pontos de risco. Só que o ausente vem de balanço revisado depois, que é informação do futuro.
- Alguns indicadores tinham pontos com sinal trocado.

Corrigi as duas coisas: o ausente passou a ser preenchido com a mediana, e o modelo passou a exigir faixas monótonas e coeficientes com o sinal certo. O acerto caiu para 48%, que é o número honesto.

### 2.6 Traduzir pontos em métrica de negócio

"234 pontos" não diz nada para quem decide. Por isso, a interface mostra **três níveis** de risco. Cada nível traz a fração de empresas, nos testes de 2021 a 2025, que pediu recuperação nos 12 meses seguintes:

| Nível | Quem entra | Pediram recuperação em 12 meses |
|---|---|---|
| 🔴 Alto | as 10% com mais pontos | **3,2%**, cerca de 1 em 31 |
| 🟡 Atenção | do 10% ao 25% | 0,9%, cerca de 1 em 115 |
| 🟢 Baixo | o resto | 0,3%, cerca de 1 em 323 |

## 3. Resultado

Validação walk-forward: em cada 30 de abril de 2021 a 2025, a lista foi feita só com dados públicos até ali, e o modelo foi treinado só com anos anteriores.

- **10 dos 21 pedidos** estavam na lista de risco alto, contra cerca de 2 num sorteio.
- A antecedência mediana foi de **6 meses**.
- A lista de risco alto tem **4,7 vezes** mais pedidos do que a média das empresas.

| Empresa | Posição na lista | O que aconteceu |
|---|---|---|
| Rio Alto Energias | 2ª de 602 (abr/2025) | comunicou o pedido de recuperação em ago/2025 |
| BBM Logística | 6ª de 617 (abr/2024) | pedido em nov/2024 |
| Gol | 18ª de 617 (abr/2023) | Chapter 11 em jan/2024 |
| Americanas | 251ª de 642 (abr/2022) | **não detectada**: fraude contábil, o balanço escondia a dívida |

O relatório completo, com a posição de cada um dos 21 pedidos, é gerado pelo próprio pipeline em [`relatorios/avaliacao.md`](relatorios/avaliacao.md). A tabela de pontos está em [`relatorios/tabela_pontos.csv`](relatorios/tabela_pontos.csv).

## 4. Arquitetura de engenharia de dados

```mermaid
flowchart LR
    CVM["Portal da CVM<br/>balanços e comunicados"]:::ext
    B["Bronze<br/>zip como veio + data + hash"]
    S["Silver<br/>tabelas limpas<br/>'vale desde' = entrega"]
    G["Gold<br/>painel empresa × 30/abr"]
    M["Scorecard<br/>pontos e níveis"]
    UI["Interface web"]:::prod
    CVM -- "baixa (semanal)" --> B -- limpa --> S -- monta --> G -- pontua --> M -- mostra --> UI
    Q["Testes de qualidade"] -. barra erro .-> S
    Q -. barra erro .-> G
    classDef ext fill:#EEECFA,stroke:#7B6CD9
    classDef prod fill:#14232E,color:#F6F4EE
```

| Camada | O que faz | Por que assim |
|---|---|---|
| **Bronze** ([`bronze.py`](src/radar/bronze.py)) | Guarda cada zip da CVM com data e hash SHA-256. Só grava se o conteúdo mudou e nunca apaga. Tem um manifesto com origem e data | A CVM sobrescreve balanços revisados, e o bronze é a única forma de saber o que era público em cada data |
| **Silver** ([`silver.py`](src/radar/silver.py)) | Lê os zips direto, sem descompactar. Filtra as 14 contas usadas, prefere o consolidado e descarta 742 linhas duplicadas. Registra de qual zip veio cada tabela (`linhagem.csv`) | Tabelas pequenas e limpas (14 MB em parquet, contra 2,7 GB de CSV) e rastreáveis |
| **Gold** ([`gold.py`](src/radar/gold.py)) | Para cada 30 de abril, monta a "foto" de cada empresa: 11 indicadores, Altman Z'' e o alvo. Tira bancos, seguradoras e empresas já em crise | Uma linha por empresa e data, pronta para treino e auditoria (5.621 empresas-ano) |
| **Qualidade** ([`qualidade.py`](src/radar/qualidade.py)) | Para o pipeline se achar balanço entregue depois da decisão, versão revisada marcada como válida, chave duplicada ou cobertura abaixo de 90% | Erro de dado em crédito vira decisão errada, então é melhor parar do que publicar uma lista errada |
| **Produto** ([`lista.py`](src/radar/lista.py), [`app/painel.py`](app/painel.py)) | Gera a lista, os níveis e os motivos. A interface só lê os arquivos prontos | A interface fica leve e não recalcula nada |

**Automação:** um workflow semanal ([`atualizar.yml`](.github/workflows/atualizar.yml)) baixa a CVM, guarda as versões novas no cache e refaz a lista. Outro workflow ([`testes.yml`](.github/workflows/testes.yml)) roda os testes em todo push.

O pipeline inteiro roda em cerca de 35 segundos num notebook comum, sem contar o download.

## 5. Arquitetura de ciência de dados

```mermaid
flowchart LR
    G["Painel gold"]:::ext --> A["1. Separa no tempo"]
    A --> F["2. Faixas"]
    F --> W["3. Peso da faixa (WOE)"]
    R["Resposta: quem pediu"] -. ensina .-> W
    W --> L["4. Regressão logística"]
    L --> P["5. Pontos e níveis"]
    P --> T["Lista de risco alto"]:::prod --> AN["Analista"]:::ext
    classDef ext fill:#EEECFA,stroke:#7B6CD9
    classDef prod fill:#14232E,color:#F6F4EE
```

| Passo | O que faz | Por que é assim |
|---|---|---|
| **1. Separa no tempo** | Para prever o ano D, treina só com os anos antes de D (walk-forward) | É como seria na vida real. Misturar anos faria o modelo "ver o futuro" e o resultado parecer melhor do que é |
| **2. Faixas** | Cada indicador vira até 4 faixas, pelos quartis do treino. Faixas vizinhas são unidas até o risco andar numa só direção | Faixa é fácil de explicar e não se assusta com valores extremos. A monotonia garante coerência: mais dívida nunca dá menos pontos |
| **3. Peso da faixa (WOE)** | Compara a fração das empresas que pediram recuperação que caiu na faixa com a fração das que não pediram | O histórico vira número: a faixa onde as empresas que quebraram se concentram pesa mais |
| **4. Regressão logística** | Decide quanto cada indicador vale no total. Um indicador com coeficiente de sinal trocado sai | Prejuízo e dívida andam juntos, e o ajuste evita contar o mesmo sinal duas vezes |
| **5. Pontos e níveis** | Na escala PDO 20, 20 pontos a mais dobram a chance relativa. Em cada indicador, a faixa mais segura vale 0. A soma dá a posição na lista | Pontos somáveis com motivo legível, e níveis com taxa histórica medida |

**Os 11 indicadores:** dívidas e obrigações sobre o ativo, empréstimos sobre o ativo, liquidez corrente, caixa sobre o ativo, lucro sobre o ativo, cobertura de juros, tamanho, patrimônio líquido negativo, prejuízo, alerta de continuidade do auditor e opinião do auditor com ressalva.

**Como a comparação foi feita:**

- Todos os métodos usam a mesma lista de 10%, os mesmos anos e os mesmos dados.
- A diferença entre métodos foi medida com bootstrap pareado por evento, com 10.000 reamostragens.
- O valor ausente é preenchido com a mediana do treino em todos os métodos, para que "ausente" não vire sinal.

## 6. Como rodar

Requer Python 3.11 ou mais novo e cerca de 500 MB livres. O primeiro download da CVM tem cerca de 140 MB.

```bash
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt     # Linux/macOS: .venv/bin/python
.venv\Scripts\python -m pip install -e .
.venv\Scripts\python -m radar tudo                         # baixa, limpa, monta, valida e gera a lista
.venv\Scripts\python -m streamlit run app/painel.py        # abre a interface no navegador
.venv\Scripts\python -m pytest                             # 18 testes com dados sintéticos
```

Também dá para rodar uma etapa por vez:

| Comando | O que faz |
|---|---|
| `python -m radar baixar` | Baixa da CVM e guarda no bronze. Com `--importar PASTA`, registra zips já baixados |
| `python -m radar silver` | Limpa e grava as tabelas |
| `python -m radar gold` | Monta o painel com os testes de qualidade |
| `python -m radar avaliar` | Roda a validação walk-forward e gera `relatorios/avaliacao.md` |
| `python -m radar lista` | Gera a lista da data mais recente |

A interface tem três abas:

- **Empresas em alerta:** a lista com nível, pontos e motivos.
- **Ficha da empresa:** cada indicador comparado com a empresa típica.
- **Como foi validado:** o resultado de cada método e cada pedido do teste.

## 7. Limitações e próximos passos

**Limitações, medidas e assumidas:**

- **Fraude não aparece no balanço.** A Americanas ficou na posição 251.
- **Balanço revisado depois da data:** 4 dos 21 pedidos do teste ficaram sem dados válidos (Bombril, InterCement, FASA e Ambipar). O bronze resolve isso daqui para frente, mas não no passado.
- **Poucos eventos:** com 21 pedidos, os intervalos de confiança são largos.
- **Sensibilidade:** o resultado do scorecard muda com o número de faixas (3 faixas: 9 pedidos; 5 faixas: 13). Mantive as 4 faixas que tinham sido registradas antes do teste, sem escolher depois de ver o resultado.
- **Pontos relativos:** os pontos só ordenam as empresas. Não são uma probabilidade de inadimplência calibrada. As taxas por nível são históricas.
- **O gatilho mais comum do estágio 3 não é público.** É o atraso de mais de 90 dias. O estudo usa o pedido de recuperação, que é público.
- **Fora do universo:** bancos, seguradoras, empresas com exercício fora de dezembro e empresas já em recuperação.
- **Data do evento:** é a data de entrega do comunicado à CVM, que pode vir alguns dias depois do pedido na Justiça.

**Próximos passos:**

1. Usar os balanços trimestrais (ITR) para atualizar a lista a cada trimestre, e não só uma vez por ano.
2. Juntar empresas do mesmo grupo econômico, que hoje aparecem separadas (por exemplo, a Rio Alto e a holding dela).
3. Calibrar os pontos para probabilidade quando houver mais anos de eventos.
4. Publicar a interface no Streamlit Community Cloud.

## 8. Estrutura do repositório

```
src/radar/        pipeline: bronze, silver, gold, eventos, scorecard, avaliacao, lista, qualidade
app/              interface Streamlit
tests/            18 testes com dados sintéticos (sem rede)
relatorios/       resultados gerados pelo pipeline
docs/             pré-registros dos testes, desvios e histórico das decisões
estudos/          estudos exploratórios, inclusive a ideia descartada
.github/          testes em todo push e atualização semanal
```

## Dados e licença

- **Dados:** Comissão de Valores Mobiliários, Portal de Dados Abertos ([dados.cvm.gov.br](https://dados.cvm.gov.br)), sob a licença ODbL. O repositório não guarda os dados: eles são baixados pelo pipeline.
- **Código:** licença MIT.
