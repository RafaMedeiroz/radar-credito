# Estudos (arquivados)

Scripts exploratórios, mantidos como registro de como se chegou ao produto. **Estão arquivados:** não fazem parte do pipeline, não têm testes e não são conferidos pelo ruff. O código de produção, testado, está em `src/radar/`.

Como rodar, se quiser reproduzir um estudo:

- Rode da raiz do repositório (os caminhos são relativos a ela), com os CSVs da CVM descompactados numa pasta `cvm/`.
- `metricas_negocio.py` e `2-credito/scorecard.py` reaproveitam o começo de outro script com `exec` sobre o texto do arquivo. É frágil de propósito: foi a forma mais rápida de explorar, e ficou assim como registro.
- As regras do evento nos estudos são as da época. O pipeline de produção mudou depois (ver `docs/desvios-2026-12.md`).

| Pasta | O que testou | Resultado |
|---|---|---|
| `1-volatilidade/` | Priorizar empresas para uma gestora pela chance de grande oscilação de preço no mês seguinte | Descartado: não superou a volatilidade passada, que é uma referência simples. Veja `docs/historico/` |
| `2-credito/` | Alerta antecipado de recuperação judicial: regressão logística, rede neural e depois o scorecard | Virou o produto. Veja `docs/credito-pre-registro.md` e `docs/scorecard-pre-registro.md` |

A primeira versão do código de produção reproduzia os números de `2-credito/scorecard.py`: 10 de 21 pedidos para o scorecard. As correções de dezembro de 2026 mudaram regras do pipeline, e esses números precisam ser refeitos (ver o README).
