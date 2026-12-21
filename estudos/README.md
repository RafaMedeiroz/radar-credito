# Estudos

Scripts exploratórios, mantidos como registro de como se chegou ao produto. Eles leem os CSVs da CVM descompactados numa pasta `cvm/` e não fazem parte do pipeline.

| Pasta | O que testou | Resultado |
|---|---|---|
| `1-volatilidade/` | Priorizar empresas para uma gestora pela chance de grande oscilação de preço no mês seguinte | Descartado: não superou a volatilidade passada, que é uma referência simples. Veja `docs/historico/` |
| `2-credito/` | Alerta antecipado de recuperação judicial: regressão logística, rede neural e depois o scorecard | Virou o produto. Veja `docs/credito-pre-registro.md` e `docs/scorecard-pre-registro.md` |

O código de produção está em `src/radar/`. Ele reproduz os números de `2-credito/scorecard.py`: 10 de 21 pedidos para o scorecard.
