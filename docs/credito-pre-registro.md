# Pré-registro: alerta antecipado de crédito

Escrito em 20/12/2026, antes de rodar o teste.

## Regra de negócio

- Resolução CMN 4.966/2021, art. 3º, § 2º, III: um pedido de recuperação judicial ou extrajudicial da contraparte é indicativo de "ativo problemático", ou seja, terceiro estágio (art. 37, III).
- Art. 37, II, e art. 38: quando o risco aumenta significativamente desde a concessão, o crédito passa ao segundo estágio, com perda esperada para toda a vida do instrumento.
- **Uso no estudo:** uma lista de vigilância que aponte com antecedência quem vai pedir recuperação ajuda o banco a reavaliar o estágio mais cedo.
- **Simplificação:** na prática, o gatilho mais comum do terceiro estágio é o atraso de mais de 90 dias, que não é público. O estudo usa só o gatilho público: o pedido de recuperação.

## Desenho do teste

- **Decisão:** todo 30 de abril, de 2016 a 2025. A data fica depois do prazo da DFP, que é 31 de março.
- **Universo:** empresas não financeiras com DFP do ano anterior entregue até a data da decisão e sem recuperação em curso.
- **Alvo:** primeiro sinal de pedido de recuperação judicial ou extrajudicial, ou de falência, nos 12 meses seguintes à decisão. O sinal vem do IPE: um documento da categoria de recuperação ou falência, ou um fato relevante cujo título cite pedido, ajuizamento ou deferimento. O nome da empresa não é usado, porque o arquivo pode trazer o nome atual em documentos antigos.
- **O que era público na data da decisão:** as tabelas de valores da CVM guardam só a última versão do balanço. Se essa versão chegou depois da data da decisão, os valores do balanço daquela empresa naquele ano são descartados e marcados como ausentes. Os textos do auditor seguem a mesma regra.

## Métodos comparados

| | Método | Por quê |
|---|---|---|
| B0 | Sorteio | Só como piso |
| **B1** | **Regressão logística com indicadores de balanço:** endividamento, patrimônio líquido negativo, liquidez corrente, caixa, rentabilidade, cobertura de juros e tamanho | **Referência principal**, próxima da análise de balanço que o banco já faz (hipótese) |
| B2 | B1 mais o alerta do auditor sobre a continuidade da empresa e o parecer que não é limpo | Informação pública que um analista atento leria |
| M1 | B2 mais entrega da DFP após o prazo, reapresentações e contagem de fatos relevantes sobre dívida nos últimos 12 meses | O que é novo no alerta, sem texto |
| M2 | Rede neural pequena com M1 mais o texto do relatório do auditor e os títulos dos fatos relevantes | O papel da rede neural: ler texto |

## Avaliação

- **Ajuste:** decisões de 2016 a 2020.
- **Teste:** decisões de 2021 a 2025, com eventos até abril de 2026, rodado uma vez.
- **Treino:** só com anos cuja janela de 12 meses já tinha terminado na data da decisão.
- **Métrica:** das empresas que pediram recuperação nos 12 meses seguintes, quantas estavam nos 10% primeiros da lista de vigilância. Também se informa quantas empresas da lista pediram de fato.
- **Critério de sucesso:** M1 ou M2 acima de B1, com intervalo de 95% do bootstrap pareado por evento acima de zero. Se não passar, o produto fica com a referência mais simples que funcionar, e a rede neural continua sem prova.
- **Ressalva:** são poucos eventos, então o intervalo tende a ser largo, e um resultado nulo pode ser só falta de poder estatístico.

## Desvios do pré-registro (registrados depois da primeira rodada)

A primeira rodada (20/12/2026) contou como "pedido" documentos de rotina de processos antigos e pedidos de terceiros. Exemplos: PDG, Wetzel, Sultepa e Manguinhos, além da Cosan, por causa do pedido da Raízen. A revisão independente mostrou que isso inflava o resultado da rede neural: o texto do auditor já cita a recuperação em curso, e a rede aprendia a reconhecer quem já estava em crise.

As correções mudam só a definição do evento e do universo. Os modelos não mudaram.

- **Pedido novo:** é o primeiro sinal depois de 5 anos sem nenhum documento de recuperação ou falência, com título que não seja de rotina (aditivo, edital, encerramento, relatório, desistência).
- **Fato relevante:** só vale se for confirmado por documento da própria empresa na categoria de recuperação, ou pelo nome dela, que passa a incluir "em recuperação".
- **Chapter 11:** passa a contar quando é aprovado em assembleia ou em reunião do conselho da própria companhia. Assim entram Gol e Azul, e ficam de fora os pedidos de subsidiárias, como a Avon.
- **Universo:** sai quem teve qualquer sinal nos 5 anos anteriores. Saem também as seguradoras, em que a conta 3.06.02 não é despesa financeira.
- **O método "GC"** (só o alerta do auditor) não estava pré-registrado. Ele aparece como referência, não como resultado principal.
- **Limitações:**
  - Empresas com exercício fora de dezembro ficam fora do universo.
  - Balanços revisados depois da decisão ficam sem valores, o que prejudica todos os métodos por igual.

## Resultado (rodada final, com as correções)

Teste com decisões de 2021 a 2025: 21 pedidos novos em cerca de 600 empresas por ano. A lista de vigilância tem cerca de 62 empresas por ano.

| Método | Pedidos que estavam na lista |
|---|---|
| Sorteio | 14% (3 de 21) |
| B1: balanço | 43% (9 de 21) |
| B2: balanço mais auditor | 52% (11 de 21) |
| M1: mais comunicados | 52% (11 de 21) |
| M2: rede neural com texto | 38% (8 de 21) |

Diferença de cada método para B1, com intervalo de 95%:

- B2: +9,5 pontos, IC [0; +23,8]
- M1: +9,5 pontos, IC [−9,5; +28,6]
- M2: −4,8 pontos, IC [−23,8; +9,5]

O critério do pré-registro não foi atendido: nenhum método novo supera B1 com intervalo inteiramente acima de zero. A revisão independente chegou aos mesmos números.

Na lista de 10%, só cerca de 3,6% das empresas pediram recuperação. Fica de fora quem quebra sem sinais no balanço, como Americanas (fraude contábil), Unigel e Ambipar, ou quem revisou o balanço depois da data da decisão.
