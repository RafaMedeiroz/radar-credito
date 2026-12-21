# Pré-registro: scorecard de crédito

Escrito em 20/12/2026, antes de rodar. Usa o mesmo universo, o mesmo evento e as mesmas datas de decisão do teste de crédito (ver `credito-pre-registro.md`, versão corrigida).

## O que é testado

| | Método | Papel |
|---|---|---|
| B1 | Regressão logística com indicadores de balanço | Referência, já medida |
| B2 | B1 mais auditor (continuidade operacional e parecer não limpo) | Melhor resultado anterior |
| **SC** | **Scorecard:** os mesmos 11 indicadores de B2, divididos em faixas | **Candidato a produto** |
| AZ | Z-score de Altman, versão Z'' para mercados emergentes, só com balanço | Referência clássica de livro-texto, sem treino |
| GB | Gradient boosting (HistGradientBoosting) com os indicadores de B2 | Desafiante no lugar da rede neural |

## Regras do scorecard

- **Indicadores contínuos:** dívidas e obrigações sobre o ativo, dívida financeira sobre o ativo, liquidez corrente, caixa sobre o ativo, lucro sobre o ativo, cobertura de juros e tamanho. Cada um vira 4 faixas pelos quartis do treino, mais uma faixa para valor ausente.
- **Indicadores sim ou não:** patrimônio líquido negativo, prejuízo, alerta de continuidade e parecer não limpo. Cada um vira 2 faixas, mais a faixa de ausente.
- **Peso de cada faixa:** WOE (peso da evidência), com suavização de 0,5 evento.
- **Modelo:** regressão logística sobre os WOE, com C = 0,5.
- **Pontos:** 20 pontos dobram a chance de pedido (escala PDO 20). Só a ordem importa para a lista.
- **Treino:** só com anos de decisão cuja janela já tinha terminado, igual aos outros métodos.

## Altman Z''

- **Fórmula:** Z'' = 6,56·X1 + 3,26·X2 + 6,72·X3 + 1,05·X4.
  - X1 = capital de giro sobre o ativo
  - X2 = reservas de lucros mais lucros ou prejuízos acumulados, sobre o ativo
  - X3 = lucro operacional (EBIT) sobre o ativo
  - X4 = patrimônio líquido sobre o passivo total
- **Uso:** quanto menor o Z'', maior o risco.
- **Simplificação:** os lucros retidos são aproximados pelas contas 2.03.04 e 2.03.05.

## Avaliação

- **Período:** teste com decisões de 2021 a 2025, 21 eventos.
- **Métrica:** acerto nos 10% do topo da lista, com bootstrap pareado por evento contra B1. Também se informa o acerto nos 20% do topo.
- **Critério para o scorecard virar o produto:** acertar pelo menos tanto quanto B1 e no máximo 1 evento a menos que B2. O ganho do scorecard é ser explicável, não acertar mais.
- **Critério para GB substituir:** só se superar B2 com intervalo de 95% inteiramente acima de zero.
- **Ressalva:** são poucos eventos, então nenhuma diferença pequena deve ser lida como prova.

## Desvios registrados depois da primeira rodada (antes da segunda)

A primeira rodada deu 57% ao scorecard, mas a tabela de pontos mostrou dois defeitos.

1. **Vazamento pela faixa "ausente".** O valor ausente vem quase sempre de um balanço revisado depois da data da decisão, o que é informação do futuro. Na primeira rodada, a faixa "ausente" ganhava pontos de risco: Ambipar e FASA receberam +21.
   - **Correção:** o valor ausente é preenchido com a mediana do treino em todos os métodos, inclusive no gradient boosting, que antes tratava o ausente por conta própria.
   - **Consequência:** a faixa "ausente" deixa de existir.
2. **Pontos com sinal invertido.** Como os indicadores se sobrepõem, o alerta do auditor e o patrimônio negativo chegaram a tirar pontos.
   - **Correção, pela prática de mercado para scorecards:**
     - as faixas de cada indicador contínuo são unidas até o risco ficar em ordem crescente ou decrescente, na direção observada no treino;
     - o modelo é refeito sem os indicadores cujo coeficiente sai com sinal invertido, até todos ficarem coerentes.

O resultado da primeira rodada (57%) foi descartado e é informado só como registro.

## Resultado (segunda rodada, com as correções)

Teste com decisões de 2021 a 2025, 21 eventos, lista com os 10% do topo:

| Método | Eventos pegos | Acerto | Eventos por 100 empresas da lista |
|---|---|---|---|
| Sorteio | 3 | 14% | ~1 |
| Altman Z'' | 7 | 33% | 2,3 |
| B1: balanço | 9 | 43% | 2,9 |
| **SC: scorecard** | **10** | **48%** | **3,3** |
| GB: gradient boosting | 10 | 48% | 3,3 |
| B2: balanço + auditor | 11 | 52% | 3,6 |

- **Critério pré-registrado do scorecard:** atendido. O SC ficou 1 evento acima de B1 e 1 abaixo de B2.
- **Gradient boosting:** não substitui B2.
- **Altman:** ficou abaixo da análise de balanço.

### Revisão independente

- Não achou vazamento de futuro nem erro de código.
- **Ponto fraco:** o acerto do scorecard depende do número de faixas. Com 3 faixas são 9 eventos (reprovaria), com 4 faixas, a especificação registrada, são 10, e com 5 faixas são 13. A especificação registrada não foi trocada depois de ver o teste.
- **Conclusão honesta:** com 21 eventos, SC, B1, B2 e GB não se distinguem estatisticamente. O motivo para escolher o scorecard é ser explicável, não acertar mais.
- **Pontos a explicar na tabela:**
  - Empresas maiores (ativo acima de cerca de R$ 260 milhões) recebem mais pontos. A hipótese é que as menores do universo sejam holdings sem operação.
  - O alerta do auditor pesa pouco, por se sobrepor a prejuízo e dívida. Na interface, ele é mostrado como alerta separado.
- **Escala:** os pontos são relativos. Cada 20 pontos a mais dobram a chance de pedido; não há probabilidade absoluta.
