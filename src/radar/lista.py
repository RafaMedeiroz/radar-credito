"""Produto: a lista de vigilância da data de decisão mais recente, com pontos e motivos."""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import config
from .avaliacao import nivel, preencher
from .gold import INDICADORES
from .scorecard import Scorecard


def gerar(T: pd.DataFrame, D: int | None = None, topo: float = config.TOPO) -> tuple[pd.DataFrame, pd.DataFrame, int]:
    D = int(D or T.D.max())
    tr, te = T[(T.D < D) & T.janela_fechada], T[T.D == D]
    tr_f, te_f = preencher(tr, te)
    sc = Scorecard().fit(tr_f)
    pts = sc.pontos(te_f).round().astype(int)
    out = te[["cnpj", "nome", "valido", "y", "data_evento"] + INDICADORES].copy()
    out = out.join(pts.add_prefix("pts_"))
    out["pontos"] = pts.sum(axis=1)
    out["motivos"] = sc.motivos(te_f, valores=te)
    out["dados_ausentes"] = ~te.valido
    out = out.sort_values(["pontos", "cnpj"], ascending=[False, True]).reset_index(drop=True)
    out.insert(0, "posicao", np.arange(1, len(out) + 1))
    out["na_lista"] = out.posicao <= int(np.ceil(topo * len(out)))
    out["nivel"] = nivel(out.posicao, pd.Series(len(out), index=out.index))
    out["D"], out["treino"] = D, f"{int(tr.D.min())}–{int(tr.D.max())}"
    return out, sc.tabela(), D


def construir(T: pd.DataFrame, raiz=None, pasta_relatorio=None) -> pd.DataFrame:
    p = config.pastas(raiz)
    p["produto"].mkdir(parents=True, exist_ok=True)
    lista, tabela, D = gerar(T)
    lista.to_parquet(p["produto"] / f"lista_{D}.parquet", index=False)
    tabela.to_csv(p["produto"] / f"tabela_pontos_{D}.csv", index=False)
    if pasta_relatorio:
        tabela.to_csv(pasta_relatorio / "tabela_pontos.csv", index=False)
    return lista
