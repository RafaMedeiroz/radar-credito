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


def test_processo_novo_que_comeca_com_documento_de_rotina_nao_some():
    _, ini = sinais_e_inicios(ipe([
        ("H", "Hi", RJ, "Edital de convocação de credores", "2023-02-01"),     # rotina: não inicia
        ("H", "Hi", RJ, "Pedido de recuperação judicial", "2023-02-20"),       # é o início
    ]))
    assert ini.data.tolist() == ["2023-02-20"]


def test_rotina_de_processo_antigo_nao_conta_como_sinal_anterior():
    _, ini = sinais_e_inicios(ipe([
        ("I", "Ii", RJ, "Pedido de recuperação judicial", "2015-01-10"),
        ("I", "Ii", RJ, "Relatório mensal de atividades", "2019-06-01"),
        ("I", "Ii", RJ, "Novo pedido de recuperação judicial", "2021-03-01"),  # 6 anos depois do pedido anterior
    ]))
    assert ini.data.tolist() == ["2015-01-10", "2021-03-01"]


def test_assembleia_que_aprova_chapter_11_conta():
    _, ini = sinais_e_inicios(ipe([
        ("J", "Ji", "Assembleia", "Assembleia aprova pedido de Chapter 11", "2024-01-25"),
    ]))
    assert ini.tipo.tolist() == ["chapter 11"]


def test_confirmacao_pelo_nome_usa_o_nome_da_epoca():
    sinais, _ = sinais_e_inicios(ipe([
        # K só passou a ter "em recuperação" no nome 3 anos depois: não confirma o fato de 2019
        ("K", "Ka S.A.", "Fato Relevante", "Pedido de recuperação judicial de credor", "2019-01-10"),
        ("K", "Ka S.A. - Em Recuperação Judicial", "Comunicado ao Mercado", "Aviso", "2022-01-10"),
        # L já usava o nome em recuperação no mês seguinte ao fato
        ("L", "La S.A.", "Fato Relevante", "Ajuizamento do pedido de recuperação judicial", "2020-03-01"),
        ("L", "La S.A. - Em Recuperação Judicial", "Comunicado ao Mercado", "Aviso", "2020-04-01"),
    ]))
    assert sinais[sinais.tipo == "fato relevante"].cnpj.tolist() == ["L"]
