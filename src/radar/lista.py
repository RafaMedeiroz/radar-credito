"""Produto: a lista de vigilância da data de decisão mais recente, com pontos e motivos."""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import config
from .avaliacao import decidido_no_empate, nivel, posicoes, preencher
from .gold import INDICADORES
from .scorecard import Scorecard


def gerar(painel: pd.DataFrame, D: int | None = None, topo: float = config.TOPO,
          modelo: Scorecard | None = None) -> tuple[pd.DataFrame, pd.DataFrame, int]:
    """Lista do ano D (padrão: o mais recente) e a tabela de pontos usada.

    Sem `modelo`, treina o scorecard com os anos anteriores de janela fechada. Com `modelo`
    (um scorecard congelado), só aplica. A ordem segue a mesma regra da validação.
    """
    D = int(D or painel.D.max())
    treino, teste = painel[(painel.D < D) & painel.janela_fechada], painel[painel.D == D]
    treino_f, teste_f = preencher(treino, teste)
    sc = modelo or Scorecard().fit(treino_f)
    pontos = sc.pontos(teste_f)
    out = teste[["cnpj", "nome", "valido", "y", "data_evento"] + INDICADORES].copy()
    out = out.join(pontos.round().astype(int).add_prefix("pts_"))
    out["score"] = pontos.sum(axis=1)
    out["pontos"] = out.score.round().astype(int)
    out["motivos"] = sc.motivos(teste_f, valores=teste)
    out["dados_ausentes"] = ~teste.valido
    k = int(np.ceil(topo * len(out)))
    out["posicao"] = posicoes(out.score, out.cnpj).astype(int)
    out["no_empate"] = decidido_no_empate(out.score, k)
    out = out.sort_values("posicao").reset_index(drop=True)
    out = out[["posicao"] + [c for c in out.columns if c != "posicao"]]
    out["na_lista"] = out.posicao <= k
    out["nivel"] = nivel(out.posicao, pd.Series(len(out), index=out.index))
    out["D"] = D
    out["treino"] = f"{int(treino.D.min())}–{int(treino.D.max())}" if len(treino) else "modelo congelado"
    return out, sc.tabela(), D


def construir(painel: pd.DataFrame, raiz=None, pasta_relatorio=None) -> pd.DataFrame:
    pastas = config.pastas(raiz)
    pastas["produto"].mkdir(parents=True, exist_ok=True)
    lista, tabela, D = gerar(painel)
    lista.to_parquet(pastas["produto"] / f"lista_{D}.parquet", index=False)
    tabela.to_csv(pastas["produto"] / f"tabela_pontos_{D}.csv", index=False)
    if pasta_relatorio:
        tabela.to_csv(pasta_relatorio / "tabela_pontos.csv", index=False)
    return lista
