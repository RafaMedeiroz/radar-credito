# Desvios registrados em 21/12/2026, depois do teste

Uma revisão independente do projeto apontou problemas no código. As correções abaixo foram feitas **depois** de ver o resultado do período de teste (2021 a 2025). Por isso:

- o número do período de teste recalculado com estas regras é uma estimativa otimista, como o anterior;
- o número novo será publicado no README seja ele maior ou menor que os 10 de 21 anteriores;
- a medida limpa passa a ser a lista congelada (ver `lista-2026-pre-registro.md`).

## O que muda no resultado do teste

| Mudança | Arquivo | Por quê | Efeito esperado |
|---|---|---|---|
| A carência de 5 anos é medida só entre sinais que não são de rotina | `src/radar/eventos.py` | Um processo novo cujo primeiro documento tinha título de rotina desaparecia: o documento era descartado, mas bloqueava os seguintes | Pode surgir algum pedido que estava perdido |
| O filtro de rotina não vale para Chapter 11 | `src/radar/eventos.py` | O padrão de rotina inclui "assembl", e o Chapter 11 vem justamente de assembleias ("Assembleia aprova Chapter 11" era descartado) | Idem |
| A confirmação do fato relevante pelo nome usa o nome dos comunicados até 6 meses depois do fato, não o nome de hoje | `src/radar/eventos.py` | O nome atual é informação posterior à decisão | Pequeno; pode tirar algum evento antigo |
| Direção de cada indicador fixada pela análise de crédito (mais dívida, menos caixa, menos lucro, menos liquidez, empresa menor, prejuízo e alerta do auditor somam risco) | `src/radar/scorecard.py` | A direção vinha da correlação no treino, e empresa maior ganhava pontos de risco (ativo acima de R$ 262 milhões somava +14) | O tamanho deve deixar de dar pontos; a ordem da lista muda |
| Desempate igual na validação e na lista: pontos e, no empate, o menor CNPJ | `src/radar/avaliacao.py`, `src/radar/lista.py` | A validação desempatava pela ordem das linhas e a lista pelo CNPJ. O relatório agora conta quantos pedidos dependem do desempate | Pode mover 1 pedido para dentro ou para fora |
| Linhas duplicadas: fica a versão mais nova e, na DRE, o período de 12 meses | `src/radar/silver.py` | Antes ficava a primeira linha que aparecia | Pequeno |

## O que não muda o passado

| Mudança | Arquivo | Efeito |
|---|---|---|
| A silver lê a DFP de cada ano do zip que era o mais recente em 30/abr do ano seguinte | `src/radar/silver.py` | Só vale para os anos que o bronze tem baixados até a data. O bronze começou em dezembro de 2026, então os anos de 2016 a 2025 continuam lidos da versão mais recente, com os indicadores de balanços revisados depois apagados |
| Bronze em release do GitHub, zip validado, data comparada como data | `src/radar/bronze.py`, `src/radar/armazenamento.py` | Engenharia; não muda números |
| Escolha da regressão logística por um só caminho (alpha = 1/C) | `src/radar/scorecard.py` | Mesmo modelo no scikit-learn 1.10 |
| Taxa por nível sem arredondar antes do "1 em N" | `src/radar/avaliacao.py` | O nível baixo passa de "1 em 323" para "1 em 327" |
