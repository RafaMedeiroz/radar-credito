# Descoberta: fontes, regras e teste de viabilidade

> **Estudo de caso.** A gestora é fictícia, assim como o processo atual dela. Empresas, normas e dados são reais e públicos. Não há recomendação de compra ou venda de ações.

## O pedido

"Quero saber quais empresas da carteira revisar primeiro."

## Regras confirmadas no texto oficial

| Regra | Fonte |
|---|---|
| Fato relevante é enviado pelo diretor de RI à CVM e às bolsas | Res. CVM 44/2021, art. 3º |
| Divulgação "sempre que possível" antes da abertura ou após o fechamento do pregão | Res. CVM 44/2021, art. 5º |
| Sigilo é exceção e acaba se houver vazamento ou oscilação atípica | Res. CVM 44/2021, art. 6º |
| DFP em até 3 meses do fim do exercício | Res. CVM 80/2022, art. 30, II, a |
| ITR em até 45 dias do fim do trimestre | Res. CVM 80/2022, art. 31, II |
| Gestor mantém política escrita de riscos; relatório de risco no mínimo mensal | Res. CVM 21/2021, art. 26 |
| Gestor responde pelos limites de composição e concentração | Res. CVM 175/2022, art. 89 |

A Res. CVM 80 foi alterada em 2025 (Resoluções 226 e 231). Os artigos 30 e 31 foram lidos no texto consolidado baixado em 20/12/2026.

## Dados

| Fonte | Conteúdo | Período | Atualização | Licença |
|---|---|---|---|---|
| CVM IPE | Lista de comunicados, com título, categoria, versão e data de entrega (sem hora) | desde 2003 | semanal | ODbL |
| CVM DFP / ITR | Balanços padronizados | desde 2010 / 2011 | semanal | ODbL |
| CVM FCA | Cadastro, inclusive código de negociação | desde 2010 | semanal | ODbL |
| CVM CDA | Carteiras mensais dos fundos: quantidade e valor de cada ação | desde 2021 | diária/semanal | ODbL |
| B3 COTAHIST | Preço diário desde 1986, sem ajuste por proventos | desde 1986 | diária | Restrita |

**Preços da B3:** a página de cotações históricas diz que os dados se destinam "estritamente à consulta informativa" e proíbe coleta automatizada, "inclusive por meio de ferramentas de inteligência artificial". Os termos de uso vedam redistribuição sem autorização. Por isso o repositório não contém nem baixa preços da B3. Esta é uma leitura dos termos públicos, não parecer jurídico.

## O que os dados mostraram

- Em 2025, uma carteira de 40 empresas recebe cerca de 800 fatos relevantes e comunicados ao mercado. Em 41 dias úteis, mais de 4 empresas comunicam no mesmo dia (`estudos/1-volatilidade/volume_comunicados.py`).
- No balanço anual de 2024, 139 de 709 empresas reapresentaram, sendo 86 de 346 com ação em bolsa. As tabelas de valores da CVM guardam só a última versão.
- A data de entrega dos comunicados não tem hora, então não se sabe se o comunicado saiu antes ou depois do pregão.

## Teste de viabilidade

O pré-registro está em [pre-registro.md](pre-registro.md) e o código, em `estudos/1-volatilidade/`. Taxa de acerto nos 20% primeiros da lista, de janeiro a novembro de 2025:

| Método | Acerto |
|---|---|
| Sem priorização | 20,3% |
| Só contar comunicados | 23,4% |
| **Volatilidade de 6 meses (referência)** | **35,9%** |
| Regressão logística | 36,6% (empate: IC95 −1,3 a +2,8 pontos) |
| Rede neural + títulos | 34,2% (não passou: IC95 −4,3 a +1,1 pontos) |

## O que não foi confirmado

- Processo real de uma gestora (premissa a validar com o cliente).
- Política de Consumo de Market Data da B3 (documento não lido).
- Se os documentos originais de versões antigas podem ser recuperados pelo link de cada versão.
- Quanto os valores mudam em cada reapresentação.

## Validação (revisão independente do código e dos dados)

Os números acima estão corretos: não há vazamento de futuro e as junções estão certas. A interpretação anterior, porém, exagerava a eficiência.

- **O rival era fraco.** Uma lista fixa, ordenada pela volatilidade de dez/2024 e nunca atualizada, acerta 36,3%, contra 35,9% da lista refeita todo mês. O ganho sobre o sorteio vem de "ação volátil continua volátil", algo que uma área de risco já sabe.
- **Comunicados não acrescentam.** Sozinhos, perdem da volatilidade nos 11 meses. Na regressão, junto com ela, o ganho é de +0,7 ponto, melhor em 6 de 11 meses.
- **O alvo não era só risco.** 49% das empresas-alvo subiram. Nas quedas fortes (10% piores), a volatilidade acha 41%, contra 20% do sorteio.
- **Preços com erro.** Exemplos: ADMF3 de R$ 0,01 para R$ 38,51; quedas reais excluídas pela regra de desdobramento. Corrigindo de três formas, o acerto varia de 34,7% a 37,9%, e a ordem dos métodos não muda.
- **Volume refeito** com as 337 empresas, inclusive as que não publicaram nada: cerca de 800 comunicados por ano, cerca de 2 empresas por dia útil típico e 41 dias com mais de 4.

**Veredito:** a eficiência do radar de oscilação como produto não está comprovada. Caminhos em avaliação: (A) risco contábil (reapresentação e parecer do auditor; em 2024, 139 de 709 empresas reapresentaram e 36 de 700 tiveram parecer não limpo), (B) radar como caso de engenharia, (C) quedas após fato relevante com preço diário licenciado.
