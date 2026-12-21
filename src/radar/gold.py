"""Camada gold: painel empresa × data de decisão, "como era naquela data".

Para cada 30 de abril (ano D):
- usa o balanço do ano D-1 só se ele já tinha sido entregue até a data;
- se a versão disponível hoje foi entregue DEPOIS da data (balanço revisado), os valores
  ficam ausentes, porque o número público na data não existe mais no arquivo da CVM;
- tira empresas financeiras e seguradoras (balanço com outra estrutura);
- tira empresas com sinal de recuperação nos 5 anos anteriores (já estão em crise);
- marca y = 1 se a empresa iniciou um pedido nos 12 meses seguintes.
"""
from __future__ import annotations

import datetime as dt

import numpy as np
import pandas as pd

from . import config, eventos

CONTINUAS = ["liab", "debt", "liq", "cash", "roa", "cov", "size"]
BINARIAS = ["negpl", "loss", "gc", "nonclean"]
INDICADORES = CONTINUAS + BINARIAS
ALTMAN = ["x1", "x2", "x3", "x4"]


def _soma(*s: pd.Series) -> pd.Series:
    return pd.concat(s, axis=1).sum(axis=1, min_count=1)


def indicadores(contas: pd.DataFrame) -> pd.DataFrame:
    """Indicadores de um ano de balanço (contas de uma só data de referência)."""
    val = contas.pivot(index="cnpj", columns="cd_conta", values="valor")
    ds = contas.pivot(index="cnpj", columns="cd_conta", values="ds_conta")
    col = lambda k, t=val: t[k] if k in t else pd.Series(np.nan, index=t.index, dtype=float if t is val else object)  # noqa: E731
    # A: ativo total, AC: ativo circulante, CX: caixa, PC: passivo circulante, PL: patrimônio líquido,
    # EMP: empréstimos e financiamentos, EBIT: resultado antes de juros, DF: despesa financeira, LL: lucro líquido
    A, AC, CX = col("1"), col("1.01"), col("1.01.01")
    PC, PL = col("2.01"), col("2.03")
    EMP = _soma(col("2.01.04"), col("2.02.01"))
    EBIT, DF, LL = col("3.05"), col("3.06.02"), col("3.11")
    esc = (contas[contas.cd_conta == "1"].set_index("cnpj").escala
           .map({"MIL": 1e3, "UNIDADE": 1}).reindex(val.index).fillna(1))
    X = pd.DataFrame({
        "liab": (A - PL) / A, "negpl": (PL < 0).astype(float), "debt": EMP / A, "liq": AC / PC, "cash": CX / A,
        "roa": LL / A, "loss": (LL < 0).astype(float), "cov": (EBIT / DF.abs()).clip(-10, 10),
        "size": np.log10((A * esc).clip(lower=1)),
    })
    lucros = col("2.03.04").fillna(0) + col("2.03.05").fillna(0)
    alt = pd.DataFrame({"x1": (AC - PC) / A, "x2": lucros / A, "x3": EBIT / A, "x4": PL / (A - PL)})
    X = pd.concat([X, alt], axis=1).replace([np.inf, -np.inf], np.nan)
    X[ALTMAN] = X[ALTMAN].clip(-5, 5)
    X["z"] = 6.56 * X.x1 + 3.26 * X.x2 + 6.72 * X.x3 + 1.05 * X.x4   # Altman Z'' (mercados emergentes)
    X = X[(A > 0).reindex(X.index, fill_value=False)]
    tem = lambda k: col(k, ds).notna()  # noqa: E731
    financeira = (col("3.01", ds).str.contains("Intermedia|Prêmio|Premio", na=False)
                  | (tem("1.01") & ~col("1.01", ds).str.contains("Circulante", na=False))
                  | (tem("3.06.02") & ~col("3.06.02", ds).str.contains("Financeir", na=False)))
    return X[~financeira.reindex(X.index, fill_value=False)]


def painel(silver: dict[str, pd.DataFrame], anos: range | list[int] | None = None,
           hoje: dt.date | None = None) -> pd.DataFrame:
    """Uma linha por empresa e ano de decisão D, com indicadores do balanço de D-1 e o alvo."""
    versoes, contas, pareceres = silver["dfp_versoes"], silver["dfp_contas"], silver["dfp_pareceres"]
    sinais, inicios = eventos.sinais_e_inicios(silver["ipe"])
    hoje_s = (hoje or dt.date.today()).isoformat()
    anos = anos or range(int(versoes.ano_ref.min()) + 1, int(versoes.ano_ref.max()) + 2)
    linhas = []
    for D in anos:
        ref, dec = D - 1, config.data_decisao(D)
        v = versoes[versoes.ano_ref == ref]
        if v.empty:
            continue
        ultima = v.sort_values("versao").groupby("cnpj").tail(1).set_index("cnpj")
        base = pd.DataFrame({"primeira_entrega": v.groupby("cnpj").entregue_em.min()}).join(
            ultima[["entregue_em", "nome"]].rename(columns={"entregue_em": "ultima_entrega"}))
        base = base[base.primeira_entrega <= dec]
        base["valido"] = base.ultima_entrega <= dec
        base["entrega_atrasada"] = base.primeira_entrega > f"{D}-03-31"
        nver = v[v.entregue_em <= dec].groupby("cnpj").versao.nunique()
        base["reapresentou"] = nver.reindex(base.index).fillna(1) > 1

        base = base.join(indicadores(contas[contas.ano_ref == ref]), how="inner")
        par = pareceres[pareceres.ano_ref == ref].set_index("cnpj")
        base["gc"] = par.incerteza_continuidade.reindex(base.index).fillna(False).astype(float)
        tipo = par.tipo_relatorio.reindex(base.index).fillna("Sem Ressalva")
        base["nonclean"] = (tipo != "Sem Ressalva").astype(float)
        base.loc[~base.valido, INDICADORES + ALTMAN + ["z"]] = np.nan

        em_curso = set(sinais[(sinais.data > f"{D - 5}-{config.DIA_DECISAO}") & (sinais.data <= dec)].cnpj)
        base = base[~base.index.isin(em_curso)]
        fim = config.data_decisao(D + 1)
        ini = inicios[(inicios.data > dec) & (inicios.data <= fim)].groupby("cnpj").agg(
            data_evento=("data", "min"), tipo_evento=("tipo", "first"), assunto_evento=("assunto", "first"))
        base = base.join(ini)
        base["y"] = base.data_evento.notna().astype(int)
        base["janela_fechada"] = fim <= hoje_s
        base["D"], base["decisao"] = D, dec
        linhas.append(base.rename_axis("cnpj").reset_index())
    return pd.concat(linhas, ignore_index=True)


def construir(silver: dict[str, pd.DataFrame], raiz=None, hoje: dt.date | None = None) -> pd.DataFrame:
    p = config.pastas(raiz)
    p["gold"].mkdir(parents=True, exist_ok=True)
    T = painel(silver, hoje=hoje)
    T.to_parquet(p["gold"] / "painel.parquet", index=False)
    sinais, inicios = eventos.sinais_e_inicios(silver["ipe"])
    inicios.to_parquet(p["gold"] / "eventos.parquet", index=False)
    return T


def ler(raiz=None) -> pd.DataFrame:
    return pd.read_parquet(config.pastas(raiz)["gold"] / "painel.parquet")
