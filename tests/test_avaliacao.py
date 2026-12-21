import numpy as np
import pandas as pd

from radar import avaliacao


def test_posicoes_desempata_pelo_cnpj():
    score = pd.Series([10.0, 20.0, 10.0, 10.0000000001], index=[5, 6, 7, 8])
    cnpj = pd.Series(["c", "a", "b", "a"], index=score.index)
    assert avaliacao.posicoes(score, cnpj).tolist() == [4, 1, 3, 2]


def test_decidido_no_empate():
    score = pd.Series([30, 20, 20, 20, 10.0])
    assert avaliacao.decidido_no_empate(score, 2).tolist() == [False, True, True, True, False]
    assert not avaliacao.decidido_no_empate(score, 4).any()     # o empate cabe inteiro na lista
    assert not avaliacao.decidido_no_empate(score, 1).any()


def test_nivel():
    pos = pd.Series(np.arange(1, 21))
    n = pd.Series(20, index=pos.index)
    niveis = avaliacao.nivel(pos, n)
    assert niveis.value_counts().to_dict() == {"baixo": 15, "atencao": 3, "alto": 2}


def test_walk_forward_e_resumo(painel_sintetico):
    r = avaliacao.walk_forward(painel_sintetico)
    assert set(r.fase) == {"ajuste", "teste"}
    for (_, g) in r.groupby("D"):
        k = int(np.ceil(0.1 * len(g)))
        for m in avaliacao.METODOS:
            assert sorted(g[f"pos_{m}"]) == list(range(1, len(g) + 1))
            assert g[f"top_{m}"].sum() == k
    # nenhum ano é treinado com ele mesmo: o primeiro ano pontuado tem pelo menos 2 anos antes
    assert r.D.min() >= painel_sintetico.D.min() + 2

    res = avaliacao.resumo(r)
    assert res["anos_teste"] == [2021, 2022, 2023, 2024, 2025]
    sc = res["metodos"]["SC"]
    assert sc["pegos"] > res["metodos"]["B0"]["pegos"]
    assert 0 <= sc["pedidos_decididos_no_empate"] <= sc["pegos"] + res["eventos_teste"]
    assert set(res["niveis"]) == {"alto", "atencao", "baixo"}
    baixo = res["niveis"]["baixo"]
    assert baixo["um_em"] == round(baixo["empresas"] / baixo["pedidos"])
    md = avaliacao.relatorio_md(res)
    assert "Scorecard" in md and "desempate" in md


def test_construir_grava_arquivos(painel_sintetico, tmp_path):
    rel = tmp_path / "relatorios"
    rel.mkdir()
    avaliacao.construir(painel_sintetico, tmp_path / "dados", rel)
    prod = tmp_path / "dados" / "produto"
    assert (prod / "avaliacao.json").exists() and (prod / "historico.parquet").exists()
    assert (rel / "avaliacao.md").exists()
