"""Leitura dos arquivos da CVM e escolha da versão de cada data de decisão."""
import datetime as dt

import pandas as pd
import pytest
from cvm_falso import PARECER_ALERTA, RUIM, SAUDAVEL, Empresa, zip_dfp, zip_ipe

from radar import bronze, config, gold, qualidade, silver


def test_ler_dfp(tmp_path):
    trimestre = {"3.11": 5.0, "3.05": 7.0}
    arq = zip_dfp(tmp_path / "dfp.zip", 2023, [
        Empresa("A", "Alfa", SAUDAVEL, entregas=[(1, "2024-03-20"), (2, "2024-06-10")]),
        Empresa("B", "Beta", RUIM, parecer=PARECER_ALERTA, so_individual=True, dre_trimestral=trimestre),
    ])
    versoes, contas, pareceres, duplicadas = silver.ler_dfp(arq, 2023)

    assert versoes.sort_values(["cnpj", "versao"]).versao.tolist() == [1, 2, 1]
    assert set(contas.cd_conta) <= set(silver.CONTAS)
    assert not contas.duplicated(["cnpj", "cd_conta"]).any()
    assert contas.set_index(["cnpj", "cd_conta"]).loc[("A", "1"), "consolidado"]
    assert not contas.set_index(["cnpj", "cd_conta"]).loc[("B", "1"), "consolidado"]
    # a DRE de B tem uma linha de 3 meses antes da de 12 meses: fica a de 12 meses
    assert duplicadas == 2
    assert contas.set_index(["cnpj", "cd_conta"]).loc[("B", "3.11"), "valor"] == RUIM["3.11"]
    p = pareceres.set_index("cnpj")
    assert p.loc["B", "incerteza_continuidade"] and not p.loc["A", "incerteza_continuidade"]
    assert p.loc["B", "tipo_relatorio"] == "Com Ressalva"


def test_ler_ipe(tmp_path):
    arq = zip_ipe(tmp_path / "ipe.zip", 2024, [
        ("A", "Alfa", "Fato Relevante", "", "2024-05-01"),
        ("B", "Beta", "Recuperação Judicial ou Extrajudicial", "Pedido", "2024-06-01"),
    ])
    i = silver.ler_ipe(arq, 2024)
    assert list(i.columns) == ["cnpj", "nome", "categoria", "assunto", "data_entrega"]
    assert i.assunto.tolist() == ["", "Pedido"]


@pytest.fixture
def bronze_com_revisao(tmp_path):
    """DFP 2023 baixada em 01/04/2024 e de novo em 01/07/2024, depois que a empresa A revisou o balanço."""
    raiz = tmp_path / "dados"
    b = raiz / "bronze"
    b.mkdir(parents=True)
    revisado = {**SAUDAVEL, "2.03": -300.0}
    abril = zip_dfp(tmp_path / "abril.zip", 2023, [Empresa("A", "Alfa", SAUDAVEL), Empresa("Z", "Zeta", SAUDAVEL)])
    julho = zip_dfp(tmp_path / "julho.zip", 2023, [
        Empresa("A", "Alfa", revisado, entregas=[(1, "2024-03-20"), (2, "2024-06-10")]),
        Empresa("Z", "Zeta", SAUDAVEL)])
    bronze.registrar(b, "dfp", 2023, abril, "t", quando="2024-04-01T100000Z")
    bronze.registrar(b, "dfp", 2023, julho, "t", quando="2024-07-01T100000Z")
    ipe = zip_ipe(tmp_path / "ipe.zip", 2024, [("Z", "Zeta", "Fato Relevante", "Resultado", "2024-05-01")])
    bronze.registrar(b, "ipe", 2024, ipe, "t", quando="2024-07-01T100000Z")
    return raiz


def test_silver_le_a_versao_de_cada_data_de_decisao(bronze_com_revisao):
    t = silver.construir(bronze_com_revisao, log=lambda *_: None)
    a = t["dfp_contas"].set_index(["cnpj", "cd_conta"]).loc[("A", "2.03"), "valor"]
    assert a == SAUDAVEL["2.03"]                               # o número público em 30/04/2024
    assert t["dfp_versoes"].query("cnpj == 'A'").versao.tolist() == [1]
    lin = pd.read_csv(config.pastas(bronze_com_revisao)["silver"] / "linhagem.csv")
    dfp = lin[lin.conjunto == "dfp"].iloc[0]
    assert dfp.modo == "na_data" and dfp.baixado_em == "2024-04-01T100000Z"

    painel = gold.painel(t, anos=[2024], hoje=dt.date(2026, 1, 1)).set_index("cnpj")
    assert painel.loc["A", "valido"]                           # com o bronze, o balanço de abril é válido
    assert painel.loc["A", "liab"] == pytest.approx(0.4)
    assert qualidade.checar_gold(painel.reset_index()) == []


def test_sem_download_ate_a_decisao_usa_o_mais_recente_e_o_gold_apaga(tmp_path):
    raiz = tmp_path / "dados"
    b = raiz / "bronze"
    b.mkdir(parents=True)
    revisado = {**SAUDAVEL, "2.03": -300.0}
    julho = zip_dfp(tmp_path / "julho.zip", 2023, [
        Empresa("A", "Alfa", revisado, entregas=[(1, "2024-03-20"), (2, "2024-06-10")]),
        Empresa("Z", "Zeta", SAUDAVEL)])
    bronze.registrar(b, "dfp", 2023, julho, "t", quando="2024-07-01T100000Z")
    ipe = zip_ipe(tmp_path / "ipe.zip", 2024, [("Z", "Zeta", "Fato Relevante", "Resultado", "2024-05-01")])
    bronze.registrar(b, "ipe", 2024, ipe, "t", quando="2024-07-01T100000Z")

    (escolha,) = silver.escolher_dfp(b)
    assert escolha["modo"] == "mais_recente"
    t = silver.construir(raiz, log=lambda *_: None)
    painel = gold.painel(t, anos=[2024], hoje=dt.date(2026, 1, 1)).set_index("cnpj")
    assert not painel.loc["A", "valido"] and pd.isna(painel.loc["A", "liab"])


def test_ate_simula_rodar_numa_data_passada(bronze_com_revisao):
    b = config.pastas(bronze_com_revisao)["bronze"]
    assert silver.escolher_dfp(b, ate="2024-03-15") == []
    (e,) = silver.escolher_dfp(b, ate="2024-04-15")
    assert e["baixado_em"] == "2024-04-01T100000Z" and e["modo"] == "na_data"
    (e,) = silver.escolher_dfp(b)
    assert e["baixado_em"] == "2024-04-01T100000Z"   # mesmo hoje, 2023 é lido como era em 30/04/2024
