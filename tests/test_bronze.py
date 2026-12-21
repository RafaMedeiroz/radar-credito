from radar import bronze


def test_nao_regrava_arquivo_igual_e_guarda_versao_antiga(tmp_path):
    raiz = tmp_path / "bronze"
    raiz.mkdir()
    arq = tmp_path / "dfp_cia_aberta_2023.zip"

    arq.write_bytes(b"versao 1")
    assert bronze.registrar(raiz, "dfp", 2023, arq, "teste", quando="2024-04-01T000000Z") == "novo"
    assert bronze.registrar(raiz, "dfp", 2023, arq, "teste", quando="2024-04-08T000000Z") == "igual"

    arq.write_bytes(b"versao 2 (balanco revisado)")
    assert bronze.registrar(raiz, "dfp", 2023, arq, "teste", quando="2024-07-01T000000Z") == "novo"

    man = bronze.manifesto(raiz)
    assert len(man) == 2
    assert all((raiz / a).exists() for a in man.arquivo)

    (_, atual, _), = bronze.mais_recentes(raiz, "dfp")
    assert atual.read_bytes() == b"versao 2 (balanco revisado)"
    (_, em_abril, _), = bronze.mais_recentes(raiz, "dfp", ate="2024-04-30")
    assert em_abril.read_bytes() == b"versao 1"
