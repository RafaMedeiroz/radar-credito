import io
import urllib.error
import zipfile

import pytest
from cvm_falso import SAUDAVEL, Empresa, zip_dfp, zip_ipe

from radar import bronze


def _ipe(tmp_path, nome, assunto):
    return zip_ipe(tmp_path / nome, 2023, [("A", "Alfa", "Fato Relevante", assunto, "2023-05-01")])


def test_nao_regrava_arquivo_igual_e_guarda_versao_antiga(tmp_path):
    raiz = tmp_path / "bronze"
    raiz.mkdir()
    v1, v2 = _ipe(tmp_path, "v1.zip", "versão 1"), _ipe(tmp_path, "v2.zip", "versão 2 (revisada)")

    assert bronze.registrar(raiz, "ipe", 2023, v1, "teste", quando="2024-04-01T000000Z") == "novo"
    assert bronze.registrar(raiz, "ipe", 2023, v1, "teste", quando="2024-04-08T000000Z") == "igual"
    assert bronze.registrar(raiz, "ipe", 2023, v2, "teste", quando="2024-07-01T000000Z") == "novo"

    man = bronze.manifesto(raiz)
    assert len(man) == 2
    assert all((raiz / a).exists() for a in man.arquivo)

    (_, atual, _), = bronze.mais_recentes(raiz, "ipe")
    assert atual.read_bytes() == v2.read_bytes()
    (_, em_abril, _), = bronze.mais_recentes(raiz, "ipe", ate="2024-04-30")
    assert em_abril.read_bytes() == v1.read_bytes()


def test_download_no_proprio_dia_da_decisao_conta(tmp_path):
    raiz = tmp_path / "bronze"
    raiz.mkdir()
    bronze.registrar(raiz, "ipe", 2023, _ipe(tmp_path, "a.zip", "antes"), "t", quando="2024-03-01T000000Z")
    bronze.registrar(raiz, "ipe", 2023, _ipe(tmp_path, "b.zip", "no dia"), "t", quando="2024-04-30T120000Z")
    bronze.registrar(raiz, "ipe", 2023, _ipe(tmp_path, "c.zip", "depois"), "t", quando="2024-05-01T000100Z")
    arq, _, quando = bronze.na_data(raiz, "ipe", 2023, "2024-04-30")
    assert quando == "2024-04-30T120000Z"
    assert bronze.na_data(raiz, "ipe", 2023, "2024-02-01") is None
    assert bronze.na_data(raiz, "ipe", 2022, "2024-04-30") is None


def test_instante():
    assert bronze.instante("2024-04-30") > bronze.instante("2024-04-30T235959Z")
    assert bronze.instante("2024-04-30") < bronze.instante("2024-05-01T000000Z")


@pytest.mark.parametrize("conteudo", [b"<html>erro 500</html>", b"PK\x03\x04cortado"])
def test_rejeita_o_que_nao_e_zip(tmp_path, conteudo):
    arq = tmp_path / "x.zip"
    arq.write_bytes(conteudo)
    with pytest.raises(bronze.ArquivoInvalido):
        bronze.registrar(tmp_path, "ipe", 2023, arq, "t")
    assert not (tmp_path / "manifesto.csv").exists()


def test_rejeita_zip_sem_o_csv_principal(tmp_path):
    arq = tmp_path / "x.zip"
    with zipfile.ZipFile(arq, "w") as zf:
        zf.writestr("outro.csv", "a;b\n")
    with pytest.raises(bronze.ArquivoInvalido, match="falta ipe_cia_aberta_2023.csv"):
        bronze.validar_zip(arq, "ipe", 2023)


def test_rejeita_zip_cortado(tmp_path):
    bom = zip_dfp(tmp_path / "bom.zip", 2023, [Empresa("A", "Alfa", SAUDAVEL)])
    cortado = tmp_path / "cortado.zip"
    cortado.write_bytes(bom.read_bytes()[:-40])
    with pytest.raises(bronze.ArquivoInvalido):
        bronze.validar_zip(cortado, "dfp", 2023)


class _Resposta(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def test_baixar_tenta_de_novo_e_valida(tmp_path, monkeypatch):
    bom = _ipe(tmp_path, "bom.zip", "ok").read_bytes()
    respostas = [urllib.error.URLError("rede caiu"), b"<html>pagina de erro</html>", bom]

    def falso(req, timeout):
        r = respostas.pop(0)
        if isinstance(r, Exception):
            raise r
        return _Resposta(r)

    monkeypatch.setattr(bronze.urllib.request, "urlopen", falso)
    raiz = tmp_path / "bronze"
    assert bronze.baixar(raiz, "ipe", 2023, espera=0) == "novo"
    assert not respostas
    assert len(bronze.manifesto(raiz)) == 1


def test_baixar_desiste_depois_das_tentativas(tmp_path, monkeypatch):
    monkeypatch.setattr(bronze.urllib.request, "urlopen", lambda req, timeout: _Resposta(b"<html>"))
    with pytest.raises(bronze.ArquivoInvalido):
        bronze.baixar(tmp_path, "ipe", 2023, espera=0)
    assert not (tmp_path / "manifesto.csv").exists()


def test_baixar_ano_ainda_nao_publicado(tmp_path, monkeypatch):
    def falso(req, timeout):
        raise urllib.error.HTTPError(req.full_url, 404, "Not Found", {}, None)

    monkeypatch.setattr(bronze.urllib.request, "urlopen", falso)
    assert bronze.baixar(tmp_path, "dfp", 2030, espera=0) == "ausente"


def test_importar_pasta(tmp_path):
    pasta = tmp_path / "cvm"
    zip_ipe(pasta / "ipe_cia_aberta_2023.zip", 2023, [("A", "Alfa", "Fato Relevante", "x", "2023-05-01")])
    zip_dfp(pasta / "dfp_cia_aberta_2023.zip", 2023, [Empresa("A", "Alfa", SAUDAVEL)])
    raiz = tmp_path / "bronze"
    raiz.mkdir()
    assert bronze.importar_pasta(raiz, pasta) == {"novo": 2, "igual": 0}
    assert bronze.importar_pasta(raiz, pasta) == {"novo": 0, "igual": 2}
