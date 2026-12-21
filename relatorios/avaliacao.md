# Resultado da validação (gerado por `python -m radar avaliar`)

Anos de teste: 2021–2025 · pedidos de recuperação no teste: 21 · empresas por ano (mediana): 617.

Cada ano foi decidido em 30/abr só com dados públicos até ali e modelos treinados só com anos anteriores.

| Método | Pedidos na lista dos 10% | Recall | Precisão | Lift | Antecedência mediana |
|---|---|---|---|---|---|
| Sorteio | 3 de 21 | 14% | 1.0% | 1.4x | 174 dias |
| Altman Z'' | 7 de 21 | 33% | 2.3% | 3.3x | 164 dias |
| Análise de balanço | 9 de 21 | 43% | 2.9% | 4.2x | 104 dias |
| Balanço + auditor | 11 de 21 | 52% | 3.6% | 5.2x | 164 dias |
| Scorecard | 10 de 21 | 48% | 3.2% | 4.7x | 176 dias |
| Gradient boosting | 10 de 21 | 48% | 3.2% | 4.7x | 169 dias |

Diferença de recall (bootstrap pareado por evento, 10.000 reamostragens):

| Comparação | Diferença | IC 95% |
|---|---|---|
| SC-B1 | +0.048 | [-0.190, +0.286] |
| SC-B2 | -0.048 | [-0.238, +0.143] |
| B2-B1 | +0.095 | [+0.000, +0.238] |
| GB-B1 | +0.048 | [-0.286, +0.381] |
| B1-B0 | +0.286 | [+0.000, +0.571] |

Quantas empresas de cada nível do scorecard pediram recuperação nos 12 meses seguintes:

| Nível | Empresas-ano | Pedidos | Taxa |
|---|---|---|---|
| alto | 308 | 10 | 3.2% |
| atencao | 458 | 4 | 0.9% |
| baixo | 2287 | 7 | 0.3% |

Pedidos do período de teste e a posição de cada um na lista do scorecard:

| Ano da lista | Empresa | Pedido em | Tipo | Posição | Na lista | Balanço válido na data |
|---|---|---|---|---|---|---|
| 2021 | ROSSI RESIDENCIAL S.A. - EM RECUPERAÇÃO JUDICIAL | 2021-05-10 | fato relevante | 85 | não | sim |
| 2022 | PARANAPANEMA S.A. - EM RECUPERAÇÃO JUDICIAL | 2022-11-30 | categoria | 7 | sim | sim |
| 2022 | FLEX GESTÃO DE RELACIONAMENTOS S.A.-EM RECUPERAÇÃO JUDICIAL | 2022-12-16 | categoria | 28 | sim | sim |
| 2022 | NEXPE PARTICIPAÇÕES S.A | 2023-02-14 | categoria | 59 | sim | sim |
| 2022 | AMERICANAS S.A. - EM RECUPERAÇÃO JUDICIAL | 2023-01-19 | fato relevante | 251 | não | sim |
| 2023 | LIGHT S.A. | 2023-05-12 | categoria | 17 | sim | sim |
| 2023 | GOL LINHAS AEREAS INTELIGENTES S.A. | 2024-01-31 | chapter 11 | 18 | sim | sim |
| 2023 | GRUPO CASAS BAHIA S.A. - EM RECUPERAÇÃO JUDICIAL | 2024-04-29 | categoria | 232 | não | sim |
| 2023 | UNIGEL PARTICIPAÇÕES S.A. | 2024-02-21 | categoria | 436 | não | sim |
| 2024 | BBM LOGÍSTICA S.A. | 2024-11-04 | categoria | 6 | sim | sim |
| 2024 | SEQUOIA LOGÍSTICA E TRANSPORTES S.A. | 2024-10-11 | categoria | 7 | sim | sim |
| 2024 | AGROGALAXY PARTICIPAÇÕES S.A. - EM RECUPERAÇÃO JUDICIAL | 2024-09-18 | fato relevante | 22 | sim | sim |
| 2024 | BOMBRIL S.A. - EM RECUPERAÇÃO JUDICIAL | 2025-02-10 | categoria | 276 | não | não (revisado depois) |
| 2024 | INTERCEMENT BRASIL S.A. - EM RECUPERAÇÃO JUDICIAL | 2024-09-16 | categoria | 281 | não | não (revisado depois) |
| 2025 | RIO ALTO ENERGIAS RENOVÁVEIS S.A. | 2025-08-12 | categoria | 2 | sim | sim |
| 2025 | AZUL S.A. | 2025-05-28 | chapter 11 | 11 | sim | sim |
| 2025 | CIA BRASILEIRA DE DISTRIBUICAO | 2026-03-10 | categoria | 79 | não | sim |
| 2025 | BRASIL BIOFUELS S.A. | 2025-07-31 | fato relevante | 111 | não | sim |
| 2025 | ENVIRONMENTAL ESG PARTICIPAÇÕES S.A.-EM RECUPERAÇÃO JUDICIAL | 2025-10-21 | fato relevante | 112 | não | sim |
| 2025 | FASA S.A. - EM RECUPERAÇÃO JUDICIAL | 2026-02-26 | fato relevante | 207 | não | não (revisado depois) |
| 2025 | AMBIPAR PARTICIP. E EMPREEND. S.A. - EM RECUPERAÇÃO JUDICIAL | 2025-10-21 | fato relevante | 215 | não | não (revisado depois) |
