import datetime as dt

import numpy as np
import pytest

from radar import gold, qualidade


@pytest.fixture
def painel(silver_minimo):
    return gold.painel(silver_minimo, anos=[2024], hoje=dt.date(2026, 1, 1)).set_index("cnpj")


def test_so_entra_balanco_entregue_ate_a_decisao(painel):
    assert "C" not in painel.index


def test_balanco_revisado_depois_fica_sem_valores(painel):
    assert painel.loc["A", "valido"] and not painel.loc["B", "valido"]
    assert painel.loc[["B"], gold.INDICADORES].isna().all().all()
    assert painel.loc[["A"], ["liab", "cash"]].notna().all().all()


def test_empresa_ja_em_crise_sai(painel):
    assert "D" not in painel.index


def test_financeira_sai(painel):
    assert "F" not in painel.index


def test_alvo_e_pedido_nos_12_meses_seguintes(painel):
    assert painel.loc["E", "y"] == 1 and painel.loc["E", "data_evento"] == "2024-08-15"
    assert painel.loc["A", "y"] == 0


def test_indicadores(painel):
    e = painel.loc["E"]
    assert e.liab == pytest.approx(1.2)          # (ativo - PL) / ativo = (1000 + 200) / 1000
    assert e.negpl == 1 and e.loss == 1 and e.gc == 1 and e.nonclean == 1
    assert e.debt == pytest.approx(0.7)
    assert np.isfinite(e.z)


def test_qualidade_aprova_painel_correto(painel):
    assert qualidade.checar_gold(painel.reset_index()) == []


def test_qualidade_pega_dado_do_futuro(painel):
    T = painel.reset_index()
    T.loc[T.cnpj == "B", "valido"] = True      # finge que a versão de junho era conhecida em abril
    T.loc[T.cnpj == "B", "liab"] = 0.5
    falhas = qualidade.checar_gold(T)
    assert any("FUTURO" in f for f in falhas)
