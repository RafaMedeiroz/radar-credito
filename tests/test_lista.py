import datetime as dt
import json

import numpy as np
import pytest

from radar import avaliacao, congelado, lista
from radar.scorecard import Scorecard


def test_lista_usa_a_mesma_ordem_da_validacao(painel_sintetico):
    L, tabela, D = lista.gerar(painel_sintetico, 2025)
    assert D == 2025
    assert L.posicao.tolist() == list(range(1, len(L) + 1))
    assert L.na_lista.sum() == int(np.ceil(0.1 * len(L)))
    assert L.score.is_monotonic_decreasing
    r = avaliacao.walk_forward(painel_sintetico)
    val = r[r.D == 2025].set_index("cnpj").pos_SC
    assert (L.set_index("cnpj").posicao == val.reindex(L.cnpj)).all()
    assert (L.motivos.str.len() > 0).any()
    assert set(tabela.columns) == {"indicador", "nome", "faixa", "pontos"}


def test_lista_com_modelo_congelado_igual_a_treinada(painel_sintetico):
    treino = painel_sintetico[(painel_sintetico.D < 2026) & painel_sintetico.janela_fechada]
    sc = Scorecard().fit(avaliacao.preencher(treino, treino)[0])
    a, _, _ = lista.gerar(painel_sintetico)
    b, _, _ = lista.gerar(painel_sintetico, modelo=Scorecard.de_dict(sc.para_dict()))
    assert a.cnpj.tolist() == b.cnpj.tolist() and a.pontos.tolist() == b.pontos.tolist()


def test_congelar_e_conferir(painel_sintetico, tmp_path):
    reg = congelado.congelar(painel_sintetico, tmp_path, 2025, agora=dt.datetime(2025, 8, 1))
    assert reg["anos_treino"] == list(range(2016, 2025))
    assert {"scorecard_2025.json", "lista_2025.csv"} <= set(reg["sha256"])
    with pytest.raises(FileExistsError):
        congelado.congelar(painel_sintetico, tmp_path, 2025)

    res = congelado.conferir(painel_sintetico, tmp_path, 2025)
    pedidos = painel_sintetico.query("D == 2025 and y == 1")
    assert res["pedidos"] == len(pedidos) and res["janela_fechada"]
    assert res["pegos"] == sum(e["na_lista"] for e in res["eventos"])
    # os pedidos sintéticos são de 01/09/2025, depois do congelamento em 01/08/2025
    assert res["pedidos_depois_do_congelamento"] == res["pedidos"]
    assert "fora da amostra" in congelado.relatorio_md(res)

    (tmp_path / "lista_2025.csv").write_text("adulterada", encoding="utf-8")
    with pytest.raises(ValueError, match="alterado"):
        congelado.conferir(painel_sintetico, tmp_path, 2025)


def test_registro_e_json_valido(painel_sintetico, tmp_path):
    congelado.congelar(painel_sintetico, tmp_path, 2026)
    reg = json.loads((tmp_path / "registro_2026.json").read_text(encoding="utf-8"))
    assert reg["conferir_a_partir_de"] == "2027-04-30"
    res = congelado.conferir(painel_sintetico, tmp_path, 2026, hoje=dt.date(2026, 12, 21))
    assert not res["janela_fechada"] and "PARCIAL" in congelado.relatorio_md(res)
