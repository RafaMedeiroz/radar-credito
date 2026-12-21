"""O pipeline inteiro pela linha de comando, com zips falsos da CVM e sem rede."""
import datetime as dt
import json
import os

import pandas as pd
import pytest
from cvm_falso import historico

from radar import __main__ as cli
from radar import config


def _data_do_arquivo(arq, quando: dt.datetime):
    t = quando.replace(tzinfo=dt.UTC).timestamp()
    os.utime(arq, (t, t))


@pytest.fixture(scope="module")
def rodado(tmp_path_factory):
    base = tmp_path_factory.mktemp("e2e")
    cvm = historico(base / "cvm", range(2015, 2022), n_empresas=80)
    for arq in cvm.glob("dfp_*.zip"):          # cada DFP foi "baixada" em 15/abr do ano seguinte
        ano = int(arq.stem.rsplit("_", 1)[1])
        _data_do_arquivo(arq, dt.datetime(ano + 1, 4, 15))
    dados, rel, mod = base / "dados", base / "relatorios", base / "modelos"
    comum = ["--dados", str(dados), "--relatorios", str(rel), "--modelos", str(mod)]
    cli.main(["baixar", "--importar", str(cvm), *comum])
    cli.main(["processar", *comum])
    cli.main(["congelar", "--ano", "2022", *comum])
    cli.main(["conferir", "--ano", "2022", *comum])
    return dados, rel, mod


def test_camadas_gravadas(rodado):
    dados, rel, _ = rodado
    p = config.pastas(dados)
    lin = pd.read_csv(p["silver"] / "linhagem.csv")
    assert (lin[lin.conjunto == "dfp"].modo == "na_data").all()
    painel = pd.read_parquet(p["gold"] / "painel.parquet")
    assert painel.D.min() == 2016 and painel.D.max() == 2022
    assert painel.y.sum() >= 10
    aval = json.loads((p["produto"] / "avaliacao.json").read_text(encoding="utf-8"))
    assert aval["anos_teste"] == [2021, 2022]
    assert (p["produto"] / "lista_2022.parquet").exists()
    assert (rel / "avaliacao.md").exists() and (rel / "tabela_pontos.csv").exists()


def test_modelo_congelado_e_conferido(rodado):
    _, rel, mod = rodado
    assert {"scorecard_2022.json", "lista_2022.csv", "registro_2022.json"} <= {a.name for a in mod.iterdir()}
    texto = (rel / "fora_da_amostra_2022.md").read_text(encoding="utf-8")
    assert "janela de 12 meses fechada" in texto


def test_ajuda(capsys):
    with pytest.raises(SystemExit) as e:
        cli.main(["--help"])
    assert e.value.code == 0
    assert "congelar" in capsys.readouterr().out
