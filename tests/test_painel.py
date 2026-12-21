"""A interface abre com arquivos de produto gerados de dados sintéticos."""
from pathlib import Path

import pytest

from radar import avaliacao, lista

AppTest = pytest.importorskip("streamlit.testing.v1").AppTest
PAINEL = Path(__file__).parents[1] / "app" / "painel.py"


@pytest.fixture
def produto(painel_sintetico, tmp_path, monkeypatch):
    p = painel_sintetico.copy()
    p.loc[p.cnpj == "000", "nome"] = "<b>Empresa</b> & Cia"
    dados = tmp_path / "dados"
    avaliacao.construir(p, dados)
    lista.construir(p, dados)
    monkeypatch.setenv("RADAR_DADOS", str(dados))
    monkeypatch.delenv("RADAR_REPO", raising=False)
    return dados


def test_interface_abre(produto):
    at = AppTest.from_file(str(PAINEL), default_timeout=60).run()
    assert not at.exception
    assert "Radar de crédito" in at.title[0].value
    assert len(at.tabs) == 3


def test_nome_da_empresa_vai_escapado(produto):
    at = AppTest.from_file(str(PAINEL), default_timeout=60).run()
    at.selectbox[0].select("<b>Empresa</b> & Cia").run()
    assert not at.exception
    textos = [m.value for m in at.markdown]
    assert any("&lt;b&gt;Empresa&lt;/b&gt; &amp; Cia" in t for t in textos)
    assert not any("### <b>Empresa</b>" in t for t in textos)


def test_sem_lista_avisa(tmp_path, monkeypatch):
    monkeypatch.setenv("RADAR_DADOS", str(tmp_path / "vazio"))
    monkeypatch.delenv("RADAR_REPO", raising=False)
    at = AppTest.from_file(str(PAINEL), default_timeout=60).run()
    assert at.error and "Nenhuma lista" in at.error[0].value
