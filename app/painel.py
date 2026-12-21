"""Interface: streamlit run app/painel.py

Lê só a pasta dados/produto (gerada por `python -m radar tudo`). Não calcula nada pesado.
Publicada (por exemplo no Streamlit Community Cloud), sem a pasta local: com a variável
RADAR_REPO=dono/repositorio, baixa os arquivos do release `dados-produto`, que o workflow
semanal atualiza.
"""
from __future__ import annotations

import html
import json
import os

import pandas as pd
import streamlit as st

from radar import armazenamento, config
from radar.scorecard import NOMES, formatar

st.set_page_config(page_title="Radar de crédito", layout="wide")
PROD = config.pastas()["produto"]


@st.cache_data(ttl=6 * 3600)
def baixar_produto(repo: str) -> int:
    PROD.mkdir(parents=True, exist_ok=True)
    return armazenamento.receber_produto(PROD, armazenamento.ReleaseGitHub(repo, armazenamento.TAG_PRODUTO))


if os.environ.get("RADAR_REPO"):
    try:
        baixar_produto(os.environ["RADAR_REPO"])
    except Exception as e:  # sem rede, usa o que já existe na pasta
        st.warning(f"Não consegui atualizar os dados publicados ({e}). Mostrando a última versão local.")

listas = sorted(PROD.glob("lista_*.parquet"))
if not listas:
    st.error("Nenhuma lista encontrada. Rode antes: `python -m radar tudo`.")
    st.stop()

NIVEL = {"alto": ("Alto", "#C0392B"), "atencao": ("Atenção", "#D68910"), "baixo": ("Baixo", "#1E8449")}


@st.cache_data
def carregar(caminho: str, versao: float):  # versao = data do arquivo: recarrega quando o pipeline roda
    L = pd.read_parquet(caminho)
    D = int(L.D.iloc[0])
    tabela = pd.read_csv(PROD / f"tabela_pontos_{D}.csv")
    hist = pd.read_parquet(PROD / "historico.parquet")
    aval = json.loads((PROD / "avaliacao.json").read_text(encoding="utf-8"))
    return L, tabela, hist, aval, D


L, tabela, hist, aval, D = carregar(str(listas[-1]), max(f.stat().st_mtime for f in PROD.iterdir()))
niv = aval["niveis"]
sc = aval["metodos"]["SC"]
taxa = {k: v["taxa"] for k, v in niv.items()}
um_em = {k: v.get("um_em") or (round(1 / v["taxa"]) if v["taxa"] else None) for k, v in niv.items()}
max_pts = int(tabela.groupby("indicador").pontos.max().sum())
anos = f"{aval['anos_teste'][0]}–{aval['anos_teste'][-1]}"
pct = lambda x: f"{100 * x:.1f}%".replace(".", ",")  # noqa: E731


def selo(k: str) -> str:
    nome, cor = NIVEL[k]
    return (f"<span style='background:{cor};color:white;padding:2px 10px;border-radius:10px;"
            f"font-weight:600'>{nome}</span>")


# ---------- cabeçalho: a pergunta e a resposta ----------
st.title("Radar de crédito: empresas abertas")
st.markdown("#### Quais empresas abertas têm mais risco de pedir recuperação judicial nos próximos 12 meses?")
st.caption(f"Lista de 30/04/{D}, feita só com balanços públicos até essa data (CVM). "
           f"Estudo técnico de risco de crédito: não é recomendação de compra ou venda.")

c = st.columns(4)
c[0].metric("Empresas monitoradas", len(L))
c[1].metric("🔴 Risco alto: revisar primeiro", int((L.nivel == "alto").sum()))
c[2].metric("🟡 Atenção", int((L.nivel == "atencao").sum()))
c[3].metric("🟢 Risco baixo", int((L.nivel == "baixo").sum()))

st.markdown(f"**O que cada nível significa:** nos testes de {anos}, das empresas classificadas em cada nível, "
            f"quantas pediram recuperação nos 12 meses seguintes.")
c = st.columns(3)
for col, k in zip(c, ["alto", "atencao", "baixo"], strict=True):
    col.markdown(f"{selo(k)}<br><span style='font-size:2rem;font-weight:700'>{pct(taxa[k])}</span><br>"
                 f"cerca de 1 em cada {um_em[k]} empresas", unsafe_allow_html=True)
st.info(f"Risco alto tem **{taxa['alto'] / taxa['baixo']:.0f} vezes** mais pedidos que o risco baixo. "
        f"O radar pôs na lista de risco alto **{sc['pegos']} dos {aval['eventos_teste']} pedidos** de {anos}, "
        f"com mediana de **{round(sc['antecedencia_mediana_dias'] / 30)} meses** de antecedência.")

aba1, aba2, aba3 = st.tabs(["Empresas em alerta", "Ficha da empresa", "Como foi validado"])

# ---------- lista ----------
with aba1:
    escolha = st.radio("Mostrar", ["Risco alto", "Alto e atenção", "Todas"], horizontal=True)
    filtro = {"Risco alto": ["alto"], "Alto e atenção": ["alto", "atencao"],
              "Todas": ["alto", "atencao", "baixo"]}[escolha]
    v = L[L.nivel.isin(filtro)].copy()
    v["Nível"] = v.nivel.map(lambda k: NIVEL[k][0])
    v["Dado confiável"] = v.dados_ausentes.map({False: "sim", True: "não: balanço revisado depois"})
    tab = v[["posicao", "nome", "Nível", "pontos", "motivos", "Dado confiável"]].rename(columns={
        "posicao": "Posição", "nome": "Empresa", "pontos": "Pontos de risco", "motivos": "Principais motivos"})
    cores = {n: f"background-color:{c};color:white" for n, c in NIVEL.values()}
    st.dataframe(tab.style.map(lambda x: cores.get(x, ""), subset=["Nível"]), hide_index=True,
                 use_container_width=True, height=520,
                 column_config={"Pontos de risco": st.column_config.ProgressColumn(
                     f"Pontos de risco (0 a {max_pts})", min_value=0, max_value=max_pts, format="%d")})
    st.caption("Pontos: soma dos sinais de risco do balanço e do auditor. Quanto mais pontos, maior o risco. "
               "Dado confiável = não: o balanço que existia em 30/abr foi substituído e a CVM só publica a última "
               "versão. A posição dessas empresas é pouco informativa.")

# ---------- ficha ----------
with aba2:
    nome = st.selectbox("Escolha a empresa", L.nome.tolist())
    e = L[L.nome == nome].iloc[0]
    k = e.nivel
    st.markdown(f"### {html.escape(nome)} &nbsp; {selo(k)}", unsafe_allow_html=True)
    c = st.columns(3)
    c[0].metric("Posição na lista", f"{int(e.posicao)}ª de {len(L)}")
    c[1].metric("Pontos de risco", f"{int(e.pontos)} de {max_pts}")
    c[2].metric("Pedidos em 12 meses neste nível (histórico)", pct(taxa[k]), help=f"Testes de {anos}")
    if e.dados_ausentes:
        st.warning("O balanço desta empresa foi revisado depois de 30/abr. Os indicadores não estão disponíveis "
                   "como eram na data, e a posição dela é pouco informativa.")
    st.markdown("**Por que ela está aqui:** cada indicador comparado com a empresa típica (mediana) da lista.")
    ind = [c[4:] for c in L.columns if c.startswith("pts_")]
    det = pd.DataFrame({
        "Indicador": [NOMES[i][0] for i in ind],
        "Esta empresa": [formatar(i, e[i]) for i in ind],
        "Empresa típica": [formatar(i, L[i].median()) for i in ind],
        "Pontos": [int(e[f"pts_{i}"]) for i in ind],
        "Máximo": [int(tabela[tabela.indicador == i].pontos.max()) for i in ind],
    }).sort_values("Pontos", ascending=False)
    st.dataframe(det, hide_index=True, use_container_width=True, column_config={
        "Pontos": st.column_config.ProgressColumn("Pontos", min_value=0, max_value=int(det.Máximo.max()), format="%d")})
    h = hist[hist.cnpj == e.cnpj].sort_values("D")
    if len(h):
        tot = hist.groupby("D").size()
        st.markdown("**Nas listas dos anos anteriores**")
        st.dataframe(pd.DataFrame({"Lista de 30/abr": h.D.values,
                                   "Posição": [f"{p}ª de {t}" for p, t in zip(h.pos_SC, tot.reindex(h.D), strict=True)],
                                   "Pediu recuperação nos 12 meses seguintes": h.y.map({1: "sim", 0: "não"}).values}),
                     hide_index=True)

# ---------- validação ----------
with aba3:
    st.markdown(f"Para cada ano de {anos}, o radar fez a lista em 30/abr só com o que era público na data e com o "
                f"modelo treinado só com anos anteriores. Depois, conferimos quem de fato pediu recuperação.")
    c = st.columns(3)
    c[0].metric("Pedidos antecipados", f"{sc['pegos']} de {aval['eventos_teste']}",
                help="Estavam na lista de risco alto")
    c[1].metric("Antecedência mediana", f"{round(sc['antecedencia_mediana_dias'] / 30)} meses")
    c[2].metric("Pedidos na lista vs. média", f"{sc['lift']:.1f}x".replace(".", ","))
    M = pd.DataFrame(aval["metodos"]).T
    st.markdown("**Quantos dos pedidos cada método teria antecipado, na mesma lista de 10%**")
    st.bar_chart(M.set_index("nome")["pegos"].astype(int).sort_values(), horizontal=True)
    st.caption("O scorecard empata com o gradient boosting e fica 1 pedido atrás da regressão com auditor. "
               "Com 21 pedidos, a diferença não é estatisticamente clara. O scorecard foi escolhido porque mostra "
               "o motivo de cada ponto.")
    st.markdown("**Cada pedido do período de teste**")
    ev = pd.DataFrame(aval["eventos"])
    st.dataframe(pd.DataFrame({"Lista de": ev.ano, "Empresa": ev.nome, "Pedido comunicado em": ev.data_evento,
                               "Posição": ev.pos_SC, "Estava na lista": ev.na_lista_SC.map({True: "sim", False: "não"}),
                               "Dado confiável": ev.dados_validos.map({True: "sim", False: "não"})}),
                 hide_index=True, use_container_width=True)
    with st.expander("Tabela de pontos do scorecard"):
        st.dataframe(tabela.drop(columns="indicador").rename(columns={"nome": "Indicador", "faixa": "Faixa",
                                                                      "pontos": "Pontos"}),
                     hide_index=True, use_container_width=True)
