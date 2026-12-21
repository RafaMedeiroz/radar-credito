"""Validação walk-forward: cada ano é testado só com o que se sabia antes dele.

Métodos comparados na mesma lista de 10%:
- sorteio (B0), Altman Z'' (AZ, fórmula pronta), análise de balanço (B1, regressão com 9
  indicadores), balanço + auditor (B2), scorecard (SC) e gradient boosting (GB).
Métrica: dos pedidos que aconteceram, quantos estavam na lista (recall nos 10% do topo).
"""
from __future__ import annotations

import json
import warnings

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier

from . import config
from .gold import INDICADORES
from .scorecard import Scorecard, regressao_logistica

warnings.filterwarnings("ignore", category=RuntimeWarning)

B1 = ["liab", "negpl", "debt", "liq", "cash", "roa", "loss", "cov", "size"]
B2 = B1 + ["gc", "nonclean"]
METODOS = {"B0": "Sorteio", "AZ": "Altman Z''", "B1": "Análise de balanço", "B2": "Balanço + auditor",
           "SC": "Scorecard", "GB": "Gradient boosting"}


def preencher(tr: pd.DataFrame, te: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Ausente = mediana do treino (o 'ausente' não vira sinal: ele depende de revisões futuras)."""
    med = tr[INDICADORES].median()
    tr, te = tr.copy(), te.copy()
    tr[INDICADORES] = tr[INDICADORES].fillna(med)
    te[INDICADORES] = te[INDICADORES].fillna(med)
    return tr, te


def _padronizar(tr, te, cols):
    q = tr[cols].quantile([.01, .99])
    f = lambda d: d[cols].clip(q.iloc[0], q.iloc[1], axis=1)  # noqa: E731
    mu, sd = f(tr).mean(), f(tr).std().replace(0, 1)
    return ((f(tr) - mu) / sd).values, ((f(te) - mu) / sd).values


def logit(tr, te, cols):
    a, b = _padronizar(tr, te, cols)
    return regressao_logistica(0.5).fit(a, tr.y).predict_proba(b)[:, 1]


def nivel(posicao: pd.Series, n: pd.Series) -> pd.Series:
    """Alto = 10% do topo (a lista), atenção = até 25%, baixo = o resto."""
    alto, atencao = np.ceil(config.TOPO * n), np.ceil(config.ATENCAO * n)
    return pd.Series(np.where(posicao <= alto, "alto", np.where(posicao <= atencao, "atencao", "baixo")), index=posicao.index)


def walk_forward(T: pd.DataFrame, topo: float = config.TOPO, semente: int = 0) -> pd.DataFrame:
    rng, out = np.random.default_rng(semente), []
    for D in sorted(T.D.unique()):
        tr, te = T[(T.D < D) & T.janela_fechada], T[T.D == D]
        if tr.D.nunique() < 2 or tr.y.sum() < 5:
            continue
        tr, te = preencher(tr, te)
        te["B0"] = rng.random(len(te))
        te["B1"] = logit(tr, te, B1)
        te["B2"] = logit(tr, te, B2)
        te["SC"] = Scorecard().fit(tr).score(te).values
        te["AZ"] = -te.z.fillna(te.z.median())
        gb = HistGradientBoostingClassifier(max_depth=3, learning_rate=0.05, max_iter=200,
                                            class_weight="balanced", random_state=0)
        te["GB"] = gb.fit(tr[B2], tr.y).predict_proba(te[B2])[:, 1]
        k = int(np.ceil(topo * len(te)))
        for m in METODOS:
            te[f"pos_{m}"] = te[m].rank(ascending=False, method="first").astype(int)
            te[f"top_{m}"] = te[f"pos_{m}"] <= k
        out.append(te)
    R = pd.concat(out, ignore_index=True)
    R["fase"] = np.where(R.D < config.INICIO_TESTE, "ajuste", "teste")
    return R


def resumo(R: pd.DataFrame, semente: int = 0) -> dict:
    rng = np.random.default_rng(semente)
    teste = R[(R.fase == "teste") & R.janela_fechada]
    ev = teste[teste.y == 1]
    res = {"anos_teste": sorted(int(a) for a in teste.D.unique()), "eventos_teste": int(len(ev)),
           "empresas_ano_mediana": int(teste.groupby("D").size().median()), "metodos": {}}
    base_precisao = teste.y.mean()
    for m, nome in METODOS.items():
        hits = ev[f"top_{m}"]
        prec = teste[teste[f"top_{m}"]].y.mean()
        dias = (pd.to_datetime(ev[hits].data_evento) - pd.to_datetime(ev[hits].decisao)).dt.days
        res["metodos"][m] = {"nome": nome, "pegos": int(hits.sum()), "recall": round(float(hits.mean()), 3),
                             "precisao": round(float(prec), 4), "lift": round(float(prec / base_precisao), 2),
                             "antecedencia_mediana_dias": int(dias.median()) if len(dias) else None,
                             "por_ano": {int(a): int(g[f"top_{m}"].sum()) for a, g in ev.groupby("D")}}
    comp = {}
    for m, ref in [("SC", "B1"), ("SC", "B2"), ("B2", "B1"), ("GB", "B1"), ("B1", "B0")]:
        d = (ev[f"top_{m}"].astype(int) - ev[f"top_{ref}"].astype(int)).values
        bs = [rng.choice(d, len(d)).mean() for _ in range(10000)]
        comp[f"{m}-{ref}"] = {"diferenca": round(float(d.mean()), 3),
                              "ic95": [round(float(np.percentile(bs, 2.5)), 3), round(float(np.percentile(bs, 97.5)), 3)]}
    res["comparacoes"] = comp
    t = teste.copy()
    n = t.groupby("D").cnpj.transform("size")
    t["nivel"] = nivel(t.pos_SC, n)
    res["niveis"] = {k: {"empresas": int(len(g)), "pedidos": int(g.y.sum()), "taxa": round(float(g.y.mean()), 4)}
                     for k, g in t.groupby("nivel")}
    res["eventos"] = [{"ano": int(r.D), "cnpj": r.cnpj, "nome": r.nome, "data_evento": r.data_evento,
                       "tipo": r.tipo_evento, "pos_SC": int(r.pos_SC), "na_lista_SC": bool(r.top_SC),
                       "dados_validos": bool(r.valido)} for r in ev.sort_values(["D", "pos_SC"]).itertuples()]
    return res


def relatorio_md(res: dict) -> str:
    L = ["# Resultado da validação (gerado por `python -m radar avaliar`)", "",
         f"Anos de teste: {res['anos_teste'][0]}–{res['anos_teste'][-1]} · pedidos de recuperação no teste: "
         f"{res['eventos_teste']} · empresas por ano (mediana): {res['empresas_ano_mediana']}.", "",
         "Cada ano foi decidido em 30/abr só com dados públicos até ali e modelos treinados só com anos anteriores.", "",
         "| Método | Pedidos na lista dos 10% | Recall | Precisão | Lift | Antecedência mediana |",
         "|---|---|---|---|---|---|"]
    for m in res["metodos"].values():
        a = m["antecedencia_mediana_dias"]
        L.append(f"| {m['nome']} | {m['pegos']} de {res['eventos_teste']} | {100 * m['recall']:.0f}% | "
                 f"{100 * m['precisao']:.1f}% | {m['lift']:.1f}x | {'—' if a is None else f'{a} dias'} |")
    L += ["", "Diferença de recall (bootstrap pareado por evento, 10.000 reamostragens):", "",
          "| Comparação | Diferença | IC 95% |", "|---|---|---|"]
    for k, c in res["comparacoes"].items():
        L.append(f"| {k} | {c['diferenca']:+.3f} | [{c['ic95'][0]:+.3f}, {c['ic95'][1]:+.3f}] |")
    L += ["", "Quantas empresas de cada nível do scorecard pediram recuperação nos 12 meses seguintes:", "",
          "| Nível | Empresas-ano | Pedidos | Taxa |", "|---|---|---|---|"]
    for k, v in res["niveis"].items():
        L.append(f"| {k} | {v['empresas']} | {v['pedidos']} | {100 * v['taxa']:.1f}% |")
    L += ["", "Pedidos do período de teste e a posição de cada um na lista do scorecard:", "",
          "| Ano da lista | Empresa | Pedido em | Tipo | Posição | Na lista | Balanço válido na data |",
          "|---|---|---|---|---|---|---|"]
    for e in res["eventos"]:
        L.append(f"| {e['ano']} | {e['nome']} | {e['data_evento']} | {e['tipo']} | {e['pos_SC']} | "
                 f"{'sim' if e['na_lista_SC'] else 'não'} | {'sim' if e['dados_validos'] else 'não (revisado depois)'} |")
    return "\n".join(L) + "\n"


def construir(T: pd.DataFrame, raiz=None, pasta_relatorio=None) -> dict:
    p = config.pastas(raiz)
    p["produto"].mkdir(parents=True, exist_ok=True)
    R = walk_forward(T)
    res = resumo(R)
    cols = ["cnpj", "nome", "D", "y", "fase", "valido"] + list(METODOS) + [f"pos_{m}" for m in METODOS]
    R[cols].to_parquet(p["produto"] / "historico.parquet", index=False)
    (p["produto"] / "avaliacao.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    if pasta_relatorio:
        (pasta_relatorio / "avaliacao.md").write_text(relatorio_md(res), encoding="utf-8")
    return res
