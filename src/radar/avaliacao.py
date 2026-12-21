"""Validação walk-forward: cada ano é testado só com o que se sabia antes dele.

Métodos comparados na mesma lista de 10%:
- sorteio (B0), Altman Z'' (AZ, fórmula pronta), análise de balanço (B1, regressão com 9
  indicadores), balanço + auditor (B2), scorecard (SC) e gradient boosting (GB).
Métrica: dos pedidos que aconteceram, quantos estavam na lista (recall nos 10% do topo).

A posição na lista usa a mesma regra aqui e no produto (`posicoes`): mais pontos primeiro e,
no empate, o menor CNPJ. Como os pontos do scorecard são somas de valores discretos, muitas
empresas empatam; o relatório informa quantos pedidos ficaram dentro ou fora da lista só por
causa do desempate.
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

BALANCO = ["liab", "negpl", "debt", "liq", "cash", "roa", "loss", "cov", "size"]   # método B1
BALANCO_AUDITOR = BALANCO + ["gc", "nonclean"]                                     # métodos B2 e GB
CASAS = 6   # pontos iguais até a 6ª casa decimal contam como empate
METODOS = {"B0": "Sorteio", "AZ": "Altman Z''", "B1": "Análise de balanço", "B2": "Balanço + auditor",
           "SC": "Scorecard", "GB": "Gradient boosting"}


def preencher(treino: pd.DataFrame, teste: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Ausente = mediana do treino (o 'ausente' não vira sinal: ele depende de revisões futuras)."""
    mediana = treino[INDICADORES].median()
    treino, teste = treino.copy(), teste.copy()
    treino[INDICADORES] = treino[INDICADORES].fillna(mediana)
    teste[INDICADORES] = teste[INDICADORES].fillna(mediana)
    return treino, teste


def _padronizar(treino, teste, cols):
    """Corta em 1% e 99% do treino e padroniza com média e desvio do treino."""
    limites = treino[cols].quantile([.01, .99])

    def cortar(d):
        return d[cols].clip(limites.iloc[0], limites.iloc[1], axis=1)

    media, desvio = cortar(treino).mean(), cortar(treino).std().replace(0, 1)
    return ((cortar(treino) - media) / desvio).values, ((cortar(teste) - media) / desvio).values


def logit(treino, teste, cols):
    """Probabilidade da regressão logística treinada em `treino`, aplicada a `teste`."""
    x_treino, x_teste = _padronizar(treino, teste, cols)
    return regressao_logistica(0.5).fit(x_treino, treino.y).predict_proba(x_teste)[:, 1]


def posicoes(score: pd.Series, cnpj: pd.Series) -> pd.Series:
    """Posição de cada empresa (1 = mais risco). Empate de pontos: o menor CNPJ vem antes."""
    ordem = pd.DataFrame({"s": score.round(CASAS).values, "c": cnpj.values}, index=score.index)
    ordem = ordem.sort_values(["s", "c"], ascending=[False, True], kind="stable")
    return pd.Series(np.arange(1, len(ordem) + 1), index=ordem.index).reindex(score.index)


def decidido_no_empate(score: pd.Series, k: int) -> pd.Series:
    """True para quem tem os mesmos pontos da k-ésima empresa, quando o empate atravessa a linha de corte."""
    s = score.round(CASAS)
    corte = s.sort_values(ascending=False).iloc[k - 1]
    empatados = s == corte
    atravessa = (s > corte).sum() + empatados.sum() > k
    return empatados & atravessa


def nivel(posicao: pd.Series, n: pd.Series) -> pd.Series:
    """Alto = 10% do topo (a lista), atenção = até 25%, baixo = o resto."""
    alto, atencao = np.ceil(config.TOPO * n), np.ceil(config.ATENCAO * n)
    rotulo = np.where(posicao <= alto, "alto", np.where(posicao <= atencao, "atencao", "baixo"))
    return pd.Series(rotulo, index=posicao.index)


def walk_forward(painel: pd.DataFrame, topo: float = config.TOPO, semente: int = 0) -> pd.DataFrame:
    """Para cada ano de decisão, treina com os anos anteriores (janela fechada) e pontua o ano."""
    rng, anos = np.random.default_rng(semente), []
    for ano in sorted(painel.D.unique()):
        treino, teste = painel[(painel.D < ano) & painel.janela_fechada], painel[painel.D == ano]
        if treino.D.nunique() < 2 or treino.y.sum() < 5:
            continue
        treino, teste = preencher(treino, teste)
        teste["B0"] = rng.random(len(teste))
        teste["B1"] = logit(treino, teste, BALANCO)
        teste["B2"] = logit(treino, teste, BALANCO_AUDITOR)
        teste["SC"] = Scorecard().fit(treino).score(teste).values
        teste["AZ"] = -teste.z.fillna(teste.z.median())
        gb = HistGradientBoostingClassifier(max_depth=3, learning_rate=0.05, max_iter=200,
                                            class_weight="balanced", random_state=0)
        teste["GB"] = gb.fit(treino[BALANCO_AUDITOR], treino.y).predict_proba(teste[BALANCO_AUDITOR])[:, 1]
        k = int(np.ceil(topo * len(teste)))
        for m in METODOS:
            teste[f"pos_{m}"] = posicoes(teste[m], teste.cnpj).astype(int)
            teste[f"top_{m}"] = teste[f"pos_{m}"] <= k
            teste[f"empate_{m}"] = decidido_no_empate(teste[m], k)
        anos.append(teste)
    resultado = pd.concat(anos, ignore_index=True)
    resultado["fase"] = np.where(resultado.D < config.INICIO_TESTE, "ajuste", "teste")
    return resultado


def resumo(resultado: pd.DataFrame, semente: int = 0) -> dict:
    """Números do período de teste: acerto de cada método, comparações, níveis e cada pedido."""
    rng = np.random.default_rng(semente)
    teste = resultado[(resultado.fase == "teste") & resultado.janela_fechada]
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
                             "pedidos_decididos_no_empate": int(ev[f"empate_{m}"].sum()),
                             "por_ano": {int(a): int(g[f"top_{m}"].sum()) for a, g in ev.groupby("D")}}
    comp = {}
    for m, ref in [("SC", "B1"), ("SC", "B2"), ("B2", "B1"), ("GB", "B1"), ("B1", "B0")]:
        d = (ev[f"top_{m}"].astype(int) - ev[f"top_{ref}"].astype(int)).values
        reamostras = [rng.choice(d, len(d)).mean() for _ in range(10000)]
        ic = [round(float(np.percentile(reamostras, q)), 3) for q in (2.5, 97.5)]
        comp[f"{m}-{ref}"] = {"diferenca": round(float(d.mean()), 3), "ic95": ic}
    res["comparacoes"] = comp
    t = teste.copy()
    n = t.groupby("D").cnpj.transform("size")
    t["nivel"] = nivel(t.pos_SC, n)
    res["niveis"] = {k: {"empresas": int(len(g)), "pedidos": int(g.y.sum()), "taxa": round(float(g.y.mean()), 6),
                         "um_em": round(len(g) / g.y.sum()) if g.y.sum() else None}
                     for k, g in t.groupby("nivel")}
    res["eventos"] = [{"ano": int(r.D), "cnpj": r.cnpj, "nome": r.nome, "data_evento": r.data_evento,
                       "tipo": r.tipo_evento, "pos_SC": int(r.pos_SC), "na_lista_SC": bool(r.top_SC),
                       "no_empate": bool(r.empate_SC), "dados_validos": bool(r.valido)}
                      for r in ev.sort_values(["D", "pos_SC"]).itertuples()]
    return res


def relatorio_md(res: dict) -> str:
    linhas = ["# Resultado da validação (gerado por `python -m radar avaliar`)", "",
         f"Anos de teste: {res['anos_teste'][0]}–{res['anos_teste'][-1]} · pedidos de recuperação no teste: "
         f"{res['eventos_teste']} · empresas por ano (mediana): {res['empresas_ano_mediana']}.", "",
         "Cada ano foi decidido em 30/abr só com dados públicos até ali e modelos treinados só com anos "
         "anteriores.", "",
         "| Método | Pedidos na lista dos 10% | Recall | Precisão | Lift | Antecedência mediana "
         "| Pedidos decididos no desempate |",
         "|---|---|---|---|---|---|---|"]
    for m in res["metodos"].values():
        a = m["antecedencia_mediana_dias"]
        linhas.append(f"| {m['nome']} | {m['pegos']} de {res['eventos_teste']} | {100 * m['recall']:.0f}% | "
                      f"{100 * m['precisao']:.1f}% | {m['lift']:.1f}x | {'—' if a is None else f'{a} dias'} | "
                      f"{m['pedidos_decididos_no_empate']} |")
    linhas += ["", "Empate: empresas com os mesmos pontos na linha de corte dos 10% são ordenadas pelo CNPJ. "
               "A última coluna conta os pedidos que entraram ou ficaram de fora da lista só por essa regra.",
               "", "Diferença de recall (bootstrap pareado por evento, 10.000 reamostragens):", "",
          "| Comparação | Diferença | IC 95% |", "|---|---|---|"]
    for k, c in res["comparacoes"].items():
        linhas.append(f"| {k} | {c['diferenca']:+.3f} | [{c['ic95'][0]:+.3f}, {c['ic95'][1]:+.3f}] |")
    linhas += ["", "Quantas empresas de cada nível do scorecard pediram recuperação nos 12 meses seguintes:", "",
               "| Nível | Empresas-ano | Pedidos | Taxa | Cerca de 1 em |", "|---|---|---|---|---|"]
    for k, v in res["niveis"].items():
        linhas.append(f"| {k} | {v['empresas']} | {v['pedidos']} | {100 * v['taxa']:.1f}% | {v['um_em'] or '—'} |")
    linhas += ["", "Pedidos do período de teste e a posição de cada um na lista do scorecard:", "",
               "| Ano da lista | Empresa | Pedido em | Tipo | Posição | Na lista | Balanço válido na data |",
               "|---|---|---|---|---|---|---|"]
    for e in res["eventos"]:
        na_lista = ("sim" if e["na_lista_SC"] else "não") + (" (no desempate)" if e.get("no_empate") else "")
        valido = "sim" if e["dados_validos"] else "não (revisado depois)"
        linhas.append(f"| {e['ano']} | {e['nome']} | {e['data_evento']} | {e['tipo']} | {e['pos_SC']} | "
                      f"{na_lista} | {valido} |")
    return "\n".join(linhas) + "\n"


def construir(painel: pd.DataFrame, raiz=None, pasta_relatorio=None) -> dict:
    pastas = config.pastas(raiz)
    pastas["produto"].mkdir(parents=True, exist_ok=True)
    resultado = walk_forward(painel)
    res = resumo(resultado)
    cols = ["cnpj", "nome", "D", "y", "fase", "valido"] + list(METODOS) + [f"pos_{m}" for m in METODOS]
    resultado[cols].to_parquet(pastas["produto"] / "historico.parquet", index=False)
    (pastas["produto"] / "avaliacao.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    if pasta_relatorio:
        (pasta_relatorio / "avaliacao.md").write_text(relatorio_md(res), encoding="utf-8")
    return res
