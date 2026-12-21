# Pré-registro do teste de viabilidade

- Universo: empresas com ação/unit em bolsa no FCA 2024/2025 e preço de fim de mês reconstruído das carteiras de fundos (CVM CDA, bloco 4: VL_MERC_POS_FINAL / QT_POS_FINAL, mediana entre fundos, mínimo 3 fundos).
- Decisão: no fim de cada mês m, ordenar as empresas para revisão. Só entra o que era público até o fim do mês m.
- Alvo: estar entre os 20% de maior |retorno| no mês m+1.
- Métrica: das empresas que mais oscilaram, quantas estavam nos 20% primeiros da lista (recall@20%). Sem priorização = 20% em média.
- Métodos: (1) sem priorização; (2) só contagem de comunicados do mês; (3) volatilidade dos últimos 6 meses (referência simples); (4) regressão logística com números; (5) rede neural pequena (MLP) com números + títulos (Assunto) dos comunicados.
- Treino walk-forward: para decidir no mês m, treina só com meses cujo alvo já era conhecido.
- Ajuste: decisões jul-dez/2024. Teste: decisões jan-nov/2025, rodado uma vez.
- Sucesso: método (4) ou (5) melhor que (3) no teste, com intervalo de 95% (bootstrap por mês) que não inclui zero. Se não, a ideia da rede neural fica como hipótese não comprovada e a referência simples é o produto.
- Simplificações: preço mensal (não diário), sem ajuste por dividendos; meses com evento de desdobramento/grupamento excluídos.
