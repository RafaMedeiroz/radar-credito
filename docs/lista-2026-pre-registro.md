# Pré-registro: lista de 30/04/2026, medida fora da amostra

Escrito em 21/12/2026, antes de congelar o modelo e antes de conferir qualquer pedido de recuperação posterior a 30/04/2026. Este arquivo entra num commit próprio, antes do commit que traz o modelo congelado.

## Por que

O período de 2021 a 2025 foi usado mais de uma vez para ajustar regras (ver `credito-pre-registro.md`, `scorecard-pre-registro.md` e `desvios-2026-12.md`). O resultado dele é uma estimativa otimista. A única medida limpa é uma lista feita antes do resultado e conferida depois.

## O que é congelado

- **Modelo:** o scorecard deste repositório, com as regras de `desvios-2026-12.md`, treinado com as decisões de 2016 a 2025 cuja janela de 12 meses já fechou.
- **Lista:** a de 30/04/2026, com todas as empresas do painel gold daquele ano, a posição e o nível de cada uma.
- **Como:** `python -m radar congelar --ano 2026`, que grava em `modelos/` o `scorecard_2026.json`, a `lista_2026.csv` e o `registro_2026.json`, com o SHA-256 de cada arquivo, a data de geração, os anos de treino e as versões das bibliotecas.
- **Registro datado:** os arquivos de `modelos/` entram num commit próprio, marcado com a tag `lista-2026`. Depois disso, nenhum arquivo de `modelos/*_2026.*` é alterado; `conferir` recusa arquivos com SHA-256 diferente do registro.

## Ressalva sobre a data

A lista é de 30/04/2026, mas o modelo é congelado em dezembro de 2026, oito meses depois. O treino não usa os pedidos de 2026 (a janela ainda está aberta), mas quem congela pode conhecê-los. Por isso a medida é dividida em duas:

- **Principal:** pedidos com data **depois do congelamento** e até 30/04/2027. Ninguém podia conhecê-los.
- **Secundária:** todos os pedidos de 01/05/2026 a 30/04/2027.

O teste totalmente limpo é a lista de 30/04/2027, congelada até essa data e conferida em maio de 2028, pelo mesmo procedimento.

## Métrica e critério

- **Métrica:** dos pedidos de recuperação das empresas da lista congelada, quantos estavam nos 10% do topo (nível alto).
- **Referência:** um sorteio poria na lista cerca de 10% dos pedidos. `conferir` informa esse número esperado.
- **Critério de utilidade:** o radar é útil se a lista tiver pelo menos o dobro do esperado num sorteio. Com poucos pedidos num só ano, um resultado abaixo disso não prova que o radar é inútil, e acima disso não prova que ele funciona: o número é informado como veio, junto com os anos de teste.
- **Universo:** só as empresas da lista congelada. Pedidos de empresas fora dela são contados à parte.

## Quando e como conferir

- **A partir de 01/05/2027**, com o bronze atualizado: `python -m radar processar` e depois `python -m radar conferir --ano 2026`.
- O resultado vai para `relatorios/fora_da_amostra_2026.md` e para o README, seja ele bom ou ruim.
