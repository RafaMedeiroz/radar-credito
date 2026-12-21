"""Dados sintéticos pequenos, no formato da camada silver."""
import pandas as pd
import pytest

BALANCO_SAUDAVEL = {"1": 1000, "1.01": 500, "1.01.01": 200, "2.01": 200, "2.01.04": 50, "2.02.01": 100,
                    "2.03": 600, "2.03.04": 100, "3.01": 800, "3.05": 150, "3.06.02": -30, "3.11": 90}
BALANCO_RUIM = {"1": 1000, "1.01": 150, "1.01.01": 5, "2.01": 600, "2.01.04": 400, "2.02.01": 300,
                "2.03": -200, "2.03.04": 0, "3.01": 400, "3.05": -50, "3.06.02": -120, "3.11": -180}


NOMES_CONTA = {"1.01": "Ativo Circulante", "3.01": "Receita de Venda de Bens e/ou Serviços",
               "3.06.02": "Despesas Financeiras"}


def contas(cnpj, ano, valores, ds=None):
    ds = {**NOMES_CONTA, **(ds or {})}
    return pd.DataFrame([{"cnpj": cnpj, "ano_ref": ano, "demonstracao": "X", "cd_conta": k,
                          "ds_conta": ds.get(k, "Conta"), "valor": float(v), "escala": "MIL", "consolidado": True}
                         for k, v in valores.items()])


@pytest.fixture
def silver_minimo():
    """Ano de referência 2023, decisão em 30/04/2024.

    A: entregou em março, sem revisão → válido.          B: entregou em março, revisou em junho → valores ausentes.
    C: entregou só em maio → fora do painel.               D: pediu recuperação em 2021 → fora (em crise).
    E: balanço ruim, pediu recuperação em ago/2024 → y=1.  F: banco (receita de intermediação) → fora.
    """
    versoes = pd.DataFrame([
        ("A", 2023, 1, "2024-03-20", "Alfa"), ("B", 2023, 1, "2024-03-25", "Beta"),
        ("B", 2023, 2, "2024-06-10", "Beta"), ("C", 2023, 1, "2024-05-15", "Gama"),
        ("D", 2023, 1, "2024-03-10", "Delta"), ("E", 2023, 1, "2024-03-28", "Épsilon"),
        ("F", 2023, 1, "2024-03-28", "Banco Fi"),
    ], columns=["cnpj", "ano_ref", "versao", "entregue_em", "nome"])
    c = pd.concat([contas(x, 2023, BALANCO_SAUDAVEL) for x in "ABCD"]
                  + [contas("E", 2023, BALANCO_RUIM),
                     contas("F", 2023, BALANCO_SAUDAVEL, {"3.01": "Receitas da Intermediação Financeira"})],
                  ignore_index=True)
    pareceres = pd.DataFrame([("E", 2023, "Com Ressalva", True)],
                             columns=["cnpj", "ano_ref", "tipo_relatorio", "incerteza_continuidade"])
    ipe = pd.DataFrame([
        ("D", "Delta", "Recuperação Judicial ou Extrajudicial", "Pedido de recuperação judicial", "2021-06-01"),
        ("E", "Épsilon", "Recuperação Judicial ou Extrajudicial", "Ajuizamento do pedido", "2024-08-15"),
        ("A", "Alfa", "Fato Relevante", "Resultado do trimestre", "2024-05-10"),
    ], columns=["cnpj", "nome", "categoria", "assunto", "data_entrega"])
    return {"dfp_versoes": versoes, "dfp_contas": c, "dfp_pareceres": pareceres, "ipe": ipe}


@pytest.fixture(scope="session")
def painel_sintetico():
    """Painel gold inventado: 300 empresas por ano, de 2016 a 2026, com risco ligado ao balanço."""
    import numpy as np

    from radar import config

    rng = np.random.default_rng(7)
    linhas = []
    for D in range(2016, 2027):
        n = 300
        liab = rng.uniform(0.1, 1.4, n)
        roa = rng.normal(0.03, 0.1, n)
        d = pd.DataFrame({
            "cnpj": [f"{i:03d}" for i in range(n)], "nome": [f"Empresa {i:03d}" for i in range(n)], "D": D,
            "liab": liab, "debt": liab * rng.uniform(0.2, 0.6, n), "liq": rng.uniform(0.2, 4, n),
            "cash": rng.uniform(0, 0.4, n), "roa": roa, "cov": rng.uniform(-3, 8, n), "size": rng.uniform(7, 11, n),
            "negpl": (liab > 1).astype(float), "loss": (roa < 0).astype(float),
            "gc": (rng.random(n) < .04).astype(float), "nonclean": (rng.random(n) < .06).astype(float),
        })
        d["z"] = 3 - 2 * d.liab + 5 * d.roa
        risco = 1 / (1 + np.exp(-(-6.5 + 3 * d.liab - 8 * d.roa + 1.5 * d.gc)))
        d["y"] = (rng.random(n) < risco).astype(int) if D < 2026 else 0
        d["decisao"] = config.data_decisao(D)
        d["data_evento"] = np.where(d.y == 1, f"{D}-09-01", None)
        d["tipo_evento"] = np.where(d.y == 1, "categoria", None)
        d["valido"] = rng.random(n) > 0.02
        d["janela_fechada"] = D < 2026
        linhas.append(d)
    return pd.concat(linhas, ignore_index=True)
