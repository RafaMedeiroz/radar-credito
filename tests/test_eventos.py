import pandas as pd

from radar.eventos import sinais_e_inicios

RJ = "Recuperação Judicial ou Extrajudicial"


def ipe(linhas):
    return pd.DataFrame(linhas, columns=["cnpj", "nome", "categoria", "assunto", "data_entrega"])


def test_so_o_primeiro_pedido_em_5_anos_conta():
    _, ini = sinais_e_inicios(ipe([
        ("A", "Alfa", RJ, "Pedido de recuperação judicial", "2018-03-01"),
        ("A", "Alfa", RJ, "Pedido de recuperação judicial", "2021-03-01"),   # 3 anos depois: ainda o mesmo processo
        ("A", "Alfa", RJ, "Pedido de recuperação judicial", "2024-06-01"),   # o sinal anterior é de 2021: não é processo novo
    ]))
    assert ini.data.tolist() == ["2018-03-01"]


def test_titulo_de_rotina_nao_inicia_processo():
    _, ini = sinais_e_inicios(ipe([("B", "Beta", RJ, "Relatório mensal de atividades", "2020-01-01")]))
    assert ini.empty


def test_fato_relevante_precisa_de_confirmacao():
    sinais, _ = sinais_e_inicios(ipe([
        ("C", "Gama", "Fato Relevante", "Pedido de recuperação judicial de controlada", "2022-05-01"),
        ("D", "Delta", "Fato Relevante", "Ajuizamento de pedido de recuperação judicial", "2022-05-01"),
        ("D", "Delta", RJ, "Petição inicial", "2022-05-03"),
        ("E", "Épsilon S.A. - EM RECUPERAÇÃO JUDICIAL", "Fato Relevante", "Protocolo do pedido de recuperação judicial", "2023-01-10"),
    ]))
    fatos = sinais[sinais.tipo == "fato relevante"]
    assert set(fatos.cnpj) == {"D", "E"}       # C não tem documento da categoria nem nome em recuperação


def test_chapter_11_de_controlada_nao_conta():
    sinais, _ = sinais_e_inicios(ipe([
        ("F", "Fi", "Assembleia", "Aprovação do pedido de Chapter 11 da Fi Inc.", "2023-01-01"),
        ("G", "Gi", "Reunião da Administração", "Aprovação do pedido de Chapter 11", "2023-01-01"),
    ]))
    assert sinais.cnpj.tolist() == ["G"]
