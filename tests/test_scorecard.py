import numpy as np
import pandas as pd
import pytest

from radar.gold import INDICADORES
from radar.scorecard import Scorecard


@pytest.fixture(scope="module")
def dados():
    rng = np.random.default_rng(1)
    n = 3000
    d = pd.DataFrame({
        "liab": rng.uniform(0.1, 1.5, n), "debt": rng.uniform(0, 0.8, n), "liq": rng.uniform(0.2, 4, n),
        "cash": rng.uniform(0, 0.4, n), "roa": rng.normal(0.03, 0.1, n), "cov": rng.uniform(-3, 8, n),
        "size": rng.uniform(7, 11, n), "gc": (rng.random(n) < .05).astype(float),
        "nonclean": (rng.random(n) < .08).astype(float), "ruido": rng.random(n),
    })
    d["negpl"] = (d.liab > 1).astype(float)
    d["loss"] = (d.roa < 0).astype(float)
    logit = -6 + 3 * d.liab - 8 * d.roa + 1.5 * d.gc - 4 * d.cash
    d["y"] = (rng.random(n) < 1 / (1 + np.exp(-logit))).astype(int)
    return d


def test_pontos_comecam_em_zero_e_coeficientes_positivos(dados):
    sc = Scorecard().fit(dados)
    assert (sc.lr.coef_[0] > 0).all()
    p = sc.pontos(dados)
    assert (p.min() >= -1e-9).all()
    tab = sc.tabela()
    assert (tab.groupby("indicador").pontos.min() == 0).all()


def test_mais_divida_nunca_da_menos_pontos(dados):
    sc = Scorecard().fit(dados)
    if "liab" in sc.vars:
        pts = sc.tabela().query("indicador == 'liab'").pontos.tolist()
        assert pts == sorted(pts)


def test_ordena_melhor_que_sorteio(dados):
    tr, te = dados.iloc[:2000], dados.iloc[2000:]
    s = Scorecard().fit(tr).score(te)
    topo = s.rank(ascending=False) <= len(te) * 0.1
    assert te.y[topo].mean() > 2 * te.y.mean()


def test_motivos_explicam_os_pontos(dados):
    sc = Scorecard().fit(dados)
    m = sc.motivos(dados.head(5))
    assert len(m) == 5 and all(isinstance(x, str) for x in m)


def test_lista_de_indicadores_bate_com_o_painel():
    sc = Scorecard()
    assert sorted(sc.continuas + sc.binarias) == sorted(INDICADORES)
