"""Testes de qualidade que rodam dentro do pipeline. Se algum falhar, o pipeline para."""
from __future__ import annotations

import pandas as pd

from . import config
from .gold import INDICADORES


class FalhaQualidade(Exception):
    pass


def _exigir(cond: bool, msg: str, falhas: list[str]) -> None:
    if not cond:
        falhas.append(msg)


def checar_silver(s: dict[str, pd.DataFrame]) -> list[str]:
    f: list[str] = []
    c = s["dfp_contas"]
    _exigir(not c.duplicated(["cnpj", "ano_ref", "cd_conta"]).any(), "dfp_contas com conta duplicada", f)
    _exigir(c.valor.notna().all(), "dfp_contas com valor vazio", f)
    v = s["dfp_versoes"]
    _exigir(not v.duplicated(["cnpj", "ano_ref", "versao"]).any(), "dfp_versoes com versão duplicada", f)
    _exigir(v.entregue_em.notna().all(), "dfp_versoes sem data de entrega", f)
    for ano, g in c[c.cd_conta == "1"].groupby("ano_ref"):
        cobertura = g.cnpj.nunique() / max(v[v.ano_ref == ano].cnpj.nunique(), 1)
        _exigir(cobertura > 0.9, f"dfp {ano}: só {cobertura:.0%} das empresas com ativo total", f)
    _exigir(s["ipe"].data_entrega.notna().all(), "ipe sem data de entrega", f)
    return f


def checar_gold(T: pd.DataFrame) -> list[str]:
    f: list[str] = []
    _exigir(not T.duplicated(["cnpj", "D"]).any(), "painel com empresa repetida no mesmo ano", f)
    dec = T.D.astype(str) + "-" + config.DIA_DECISAO
    _exigir((T.primeira_entrega <= dec).all(), "DADO DO FUTURO: balanço entregue depois da decisão", f)
    _exigir((T[T.valido].ultima_entrega <= dec[T.valido]).all(), "DADO DO FUTURO: versão revisada usada como válida", f)
    _exigir(T.loc[~T.valido, INDICADORES].isna().all().all(), "indicador preenchido em balanço revisado depois", f)
    _exigir((T[T.y == 1].data_evento > T[T.y == 1].decisao).all(), "evento anterior à decisão marcado como alvo", f)
    return f


def garantir(falhas: list[str]) -> None:
    if falhas:
        raise FalhaQualidade("\n".join(falhas))
