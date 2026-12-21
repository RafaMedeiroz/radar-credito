# Modelos congelados

Esta pasta guarda os modelos e as listas congelados para a medida fora da amostra. Ela começa vazia: os arquivos só são criados ao rodar o pipeline com os dados reais da CVM.

Para cada ano de decisão D, `python -m radar congelar --ano D` grava:

- `scorecard_D.json`: cortes, pesos e coeficientes, o bastante para pontuar sem treinar;
- `lista_D.csv`: posição, pontos e nível de cada empresa;
- `registro_D.json`: data de geração, anos de treino, versões das bibliotecas e SHA-256 dos arquivos.

Regras:

- Os três arquivos entram num commit próprio, com a tag `lista-D` (por exemplo, `lista-2026`).
- Depois disso, nenhum deles é alterado. `python -m radar conferir --ano D` recusa arquivos cujo SHA-256 não bate com o registro.
- O critério de cada lista é escrito antes, num pré-registro em `docs/` (ver `docs/lista-2026-pre-registro.md`).
