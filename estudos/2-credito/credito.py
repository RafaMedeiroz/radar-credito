"""Teste de viabilidade: alerta antecipado de recuperação judicial (ver docs/credito-pre-registro.md)."""
import re, warnings
import numpy as np, pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.neural_network import MLPClassifier
from sklearn.preprocessing import StandardScaler
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.decomposition import TruncatedSVD
warnings.filterwarnings("ignore")
RD = lambda p, **k: pd.read_csv("cvm/" + p, sep=";", encoding="latin1", dtype=str, **k)
YEARS = range(2016, 2026)  # anos de decisão (30/abr)

# ---------- eventos e comunicados (IPE) ----------
ipe = pd.concat([RD(f"ipe_cia_aberta_{y}/ipe_cia_aberta_{y}.csv", usecols=["CNPJ_Companhia", "Nome_Companhia", "Categoria", "Assunto", "Data_Entrega"]) for y in range(2015, 2027)])
ipe = ipe.rename(columns={"CNPJ_Companhia": "c", "Data_Entrega": "d", "Nome_Companhia": "Nome"}); ipe["Assunto"] = ipe.Assunto.fillna("")
cat_ev = ipe.Categoria.str.contains("Recuperação Judicial|Falência", na=False)
fr_ev = (ipe.Categoria == "Fato Relevante") & ipe.Assunto.str.contains(
    r"(?i)(pedido|ajuiz|requer|deferi|protocol|ingress|ajuíz).{0,40}(recupera[çc][ãa]o (judicial|extrajudicial)|fal[êe]ncia)", regex=True)
# início de processo NOVO (alvo): primeiro sinal após 5 anos (1.826 dias) sem documentos de recuperação/falência
nome_atual = ipe.sort_values("d").groupby("c").Nome.last()
ROTINA = r"(?i)aditiv|aditament|encerramento|edital|monitoramento|relat[óo]rio|assembl|AGC|UPI|manifesta|desist|cumprimento"
catd = ipe[cat_ev][["c", "d"]].rename(columns={"d": "dc"})
fr = ipe[fr_ev][["c", "d", "Assunto"]]
m = fr.merge(catd, on="c"); dd = (pd.to_datetime(m.dc) - pd.to_datetime(m.d)).dt.days
conf = set(map(tuple, m[(dd >= -7) & (dd <= 183)][["c", "d"]].values))
fr["ok"] = [(c, d) in conf or bool(re.search("RECUPERA|FAL[ÊE]NCIA", str(nome_atual.get(c, "")))) for c, d in zip(fr.c, fr.d)]
ch11 = ipe[ipe.Categoria.isin(["Assembleia", "Reunião da Administração"]) & ipe.Assunto.str.contains(r"(?i)chapter 11", regex=True) & ~ipe.Assunto.str.contains(r"(?i)\b(Inc|LLC|Ltd|subsidi|controlad)", regex=True)][["c", "d", "Assunto"]]
SIG = pd.concat([ipe[cat_ev][["c", "d", "Assunto"]], fr[fr.ok][["c", "d", "Assunto"]], ch11]).sort_values(["c", "d"])
SIG["prev"] = pd.to_datetime(SIG.groupby("c").d.shift())
SIG["gap"] = (pd.to_datetime(SIG.d) - SIG.prev).dt.days
START = SIG[(SIG.prev.isna() | (SIG.gap > 1826)) & ~SIG.Assunto.str.contains(ROTINA, regex=True)][["c", "d"]]
EV = SIG[["c", "d"]]                           # qualquer sinal confirmado: define "em curso"
print("inícios de processo:", len(START), "| fatos relevantes descartados (de controlada/terceiro):", int((~fr.ok).sum()))
DEBT = r"(?i)renegocia|reperfil|vencimento antecipado|waiver|covenant|inadimpl|credor|standstill|default|reestrutura|rebaixamento|rating|liquidez"
fc = ipe[ipe.Categoria.isin(["Fato Relevante", "Comunicado ao Mercado"])].copy()
fc["debt"] = fc.Assunto.str.contains(DEBT, regex=True)

# ---------- balanços (DFP), só o que era público na data ----------
def conta(df, cod):
    x = df[df.CD_CONTA == cod]
    DUP[0] += int(x.CNPJ_CIA.duplicated().sum())
    return x.drop_duplicates("CNPJ_CIA").set_index("CNPJ_CIA").VL_CONTA.astype(float)
DUP = [0]

rows = []
for D in YEARS:
    y = D - 1; dec = f"{D}-04-30"; f = f"dfp_cia_aberta_{y}/dfp_cia_aberta"
    idx = RD(f"{f}_{y}.csv"); idx = idx[idx.DT_REFER == f"{y}-12-31"]
    idx["v"] = idx.VERSAO.astype(int)
    first = idx.groupby("CNPJ_CIA").DT_RECEB.min(); lastv = idx.sort_values("v").groupby("CNPJ_CIA").tail(1).set_index("CNPJ_CIA")
    nver = idx[idx.DT_RECEB <= dec].groupby("CNPJ_CIA").v.nunique()
    base = pd.DataFrame({"first": first}).join(lastv[["DT_RECEB", "v"]]).rename(columns={"DT_RECEB": "last"})
    base = base[base["first"] <= dec]
    base["valido"] = base["last"] <= dec            # valores só existem na última versão
    base["late"] = (base["first"] > f"{D}-03-31").astype(int)
    base["reap"] = (nver.reindex(base.index).fillna(1) > 1).astype(int)
    st = {}
    for t in ("BPA", "BPP", "DRE"):
        a = RD(f"{f}_{t}_con_{y}.csv", usecols=["CNPJ_CIA", "DT_REFER", "ORDEM_EXERC", "CD_CONTA", "DS_CONTA", "VL_CONTA", "ESCALA_MOEDA"])
        b = RD(f"{f}_{t}_ind_{y}.csv", usecols=["CNPJ_CIA", "DT_REFER", "ORDEM_EXERC", "CD_CONTA", "DS_CONTA", "VL_CONTA", "ESCALA_MOEDA"])
        a = a[(a.ORDEM_EXERC == "ÚLTIMO") & (a.DT_REFER == f"{y}-12-31")]; b = b[(b.ORDEM_EXERC == "ÚLTIMO") & (b.DT_REFER == f"{y}-12-31")]
        b = b[~b.CNPJ_CIA.isin(a.CNPJ_CIA)]   # consolidado quando houver
        st[t] = pd.concat([a, b])
    bpa, bpp, dre = st["BPA"], st["BPP"], st["DRE"]
    fin = set(dre[(dre.CD_CONTA == "3.01") & dre.DS_CONTA.str.contains("Intermedia|Prêmio|Premio", na=False)].CNPJ_CIA) | \
          set(bpa[(bpa.CD_CONTA == "1.01") & ~bpa.DS_CONTA.str.contains("Circulante", na=False)].CNPJ_CIA) | \
          set(dre[(dre.CD_CONTA == "3.06.02") & ~dre.DS_CONTA.str.contains("Financeir", na=False)].CNPJ_CIA)
    A = conta(bpa, "1"); AC = conta(bpa, "1.01"); CX = conta(bpa, "1.01.01"); PC = conta(bpp, "2.01"); PL = conta(bpp, "2.03")
    EMP = conta(bpp, "2.01.04").add(conta(bpp, "2.02.01"), fill_value=0)
    EBIT = conta(dre, "3.05"); DF = conta(dre, "3.06.02"); LL = conta(dre, "3.11")
    esc = bpa.drop_duplicates("CNPJ_CIA").set_index("CNPJ_CIA").ESCALA_MOEDA.map({"MIL": 1e3, "UNIDADE": 1}).fillna(1)
    X = pd.DataFrame({"liab": (A - PL) / A, "negpl": (PL < 0).astype(float), "debt": EMP / A, "liq": AC / PC, "cash": CX / A,
                      "roa": LL / A, "loss": (LL < 0).astype(float), "cov": (EBIT / DF.abs()).clip(-10, 10), "size": np.log10((A * esc).clip(lower=1))})
    X = X.replace([np.inf, -np.inf], np.nan); X = X[(A > 0).reindex(X.index, fill_value=False)]
    base = base[~base.index.isin(fin)].join(X, how="inner")
    # auditor
    par = RD(f"{f}_parecer_{y}.csv"); par = par[(par.DT_REFER == f"{y}-12-31") & (par.TP_PARECER_DECL == "Relatório do Auditor Independente")]
    txt = par.groupby("CNPJ_CIA").TXT_PARECER_DECL.agg(lambda s: " ".join(s.fillna("")))
    tip = par.dropna(subset=["TP_RELAT_AUD"]).groupby("CNPJ_CIA").TP_RELAT_AUD.first()
    base["aud_txt"] = txt.reindex(base.index).fillna("")
    base["gc"] = base.aud_txt.str.replace(r"\s+", " ", regex=True).str.contains(
        r"(?i)incerteza (relevante|significativa) (relacionada|relativa) (com|à|a) (a )?continuidade operacional", regex=True).astype(float)
    base["nonclean"] = (tip.reindex(base.index).fillna("Sem Ressalva") != "Sem Ressalva").astype(float)
    # versão revisada depois da decisão: valores e textos não eram públicos -> ausentes
    vcols = ["liab", "negpl", "debt", "liq", "cash", "roa", "loss", "cov", "size", "gc", "nonclean"]
    base.loc[~base.valido, vcols] = np.nan; base.loc[~base.valido, "aud_txt"] = ""
    # comunicados dos 12 meses anteriores
    lo = f"{D-1}-04-30"; w = fc[(fc.d > lo) & (fc.d <= dec)]
    g = w.groupby("c").agg(n_fr=("Categoria", lambda s: (s == "Fato Relevante").sum()), n_debt=("debt", "sum"), tit=("Assunto", " | ".join))
    base = base.join(g, how="left"); base[["n_fr", "n_debt"]] = base[["n_fr", "n_debt"]].fillna(0); base["tit"] = base.tit.fillna("")
    # recuperação em curso (exclui) e alvo
    in_rj = set(EV[(EV.d > f"{D-5}-04-30") & (EV.d <= dec)].c); hi = f"{D+1}-04-30"
    base = base[~base.index.isin(in_rj)]
    base["y"] = base.index.isin(set(START[(START.d > dec) & (START.d <= hi)].c)).astype(int)
    base["D"] = D; rows.append(base.reset_index().rename(columns={"index": "c", "CNPJ_CIA": "c"}))
T = pd.concat(rows, ignore_index=True); print("linhas de conta duplicadas descartadas:", DUP[0])
print(T.groupby("D").agg(empresas=("c", "size"), eventos=("y", "sum"), sem_valores=("valido", lambda s: int((~s).sum()))).T.to_string())

# ---------- modelos ----------
NUM_B1 = ["liab", "negpl", "debt", "liq", "cash", "roa", "loss", "cov", "size"]
NUM_B2 = NUM_B1 + ["gc", "nonclean"]
NUM_M1 = NUM_B2 + ["late", "reap", "n_fr", "n_debt"]
def prep(tr, te, cols):
    q = tr[cols].quantile([.01, .99]); med = tr[cols].median()
    f = lambda d: d[cols].clip(q.iloc[0], q.iloc[1], axis=1).fillna(med)
    s = StandardScaler().fit(f(tr)); return s.transform(f(tr)), s.transform(f(te))
def logit(tr, te, cols):
    a, b = prep(tr, te, cols); return LogisticRegression(C=0.5, class_weight="balanced", max_iter=2000).fit(a, tr.y).predict_proba(b)[:, 1]
def nn(tr, te):
    a, b = prep(tr, te, NUM_M1)
    parts_a, parts_b = [a], [b]
    for col, k in (("aud_txt", 16), ("tit", 8)):
        tf = TfidfVectorizer(min_df=5, max_features=20000, ngram_range=(1, 2), strip_accents="unicode", sublinear_tf=True).fit(tr[col])
        sv = TruncatedSVD(k, random_state=0).fit(tf.transform(tr[col]))
        parts_a.append(sv.transform(tf.transform(tr[col]))); parts_b.append(sv.transform(tf.transform(te[col])))
    A, B = np.hstack(parts_a), np.hstack(parts_b); yy = tr.y.values
    pos = np.where(yy == 1)[0]; rep = np.r_[np.arange(len(yy)), np.repeat(pos, max(1, int(0.2 * len(yy) / max(len(pos), 1))))]
    return np.mean([MLPClassifier((16,), alpha=1e-1, max_iter=400, random_state=s).fit(A[rep], yy[rep]).predict_proba(B)[:, 1] for s in range(5)], axis=0)

rng = np.random.default_rng(0); out = []
for D in YEARS:
    te = T[T.D == D].copy(); tr = T[T.D < D]
    if tr.D.nunique() < 2 or tr.y.sum() < 5: continue
    te["B0"] = rng.random(len(te)); te["B1"] = logit(tr, te, NUM_B1); te["B2"] = logit(tr, te, NUM_B2)
    te["M1"] = logit(tr, te, NUM_M1); te["M2"] = nn(tr, te); te["GC"] = te.gc.fillna(0) + 1e-3 * te.B1
    k = int(np.ceil(.1 * len(te)))
    for m in ["B0", "B1", "B2", "GC", "M1", "M2"]:
        te["top_" + m] = te[m].rank(ascending=False, method="first") <= k
    out.append(te)
R = pd.concat(out); R["fase"] = np.where(R.D <= 2020, "ajuste", "teste")
M = ["B0", "B1", "B2", "GC", "M1", "M2"]
ev = R[R.y == 1]
print("\nAcerto (eventos nos 10% primeiros / eventos):")
print(ev.groupby("fase")[["top_" + m for m in M]].mean().round(3).assign(eventos=ev.groupby("fase").size()).to_string())
print("\nPrecisão (eventos / tamanho da lista de 10%):")
print(pd.DataFrame({m: R[R["top_" + m]].groupby("fase").y.mean() for m in M}).round(3).to_string())
E = ev[ev.fase == "teste"]
for m in ["B2", "M1", "M2", "GC"]:
    d = (E["top_" + m].astype(int) - E["top_B1"].astype(int)).values
    bs = [rng.choice(d, len(d)).mean() for _ in range(10000)]
    print(f"{m} - B1: {d.mean():+.3f}  IC95 [{np.percentile(bs,2.5):+.3f}, {np.percentile(bs,97.5):+.3f}]  eventos {len(d)}")
d = (E["top_B1"].astype(int) - E["top_B0"].astype(int)).values; bs = [rng.choice(d, len(d)).mean() for _ in range(10000)]
print(f"B1 - sorteio: {d.mean():+.3f}  IC95 [{np.percentile(bs,2.5):+.3f}, {np.percentile(bs,97.5):+.3f}]")
print("\npor ano de teste:"); print(R[R.fase == "teste"].groupby("D").apply(lambda g: pd.Series({"n": len(g), "eventos": g.y.sum(), **{m: int(g[g.y == 1]["top_" + m].sum()) for m in M}})).to_string())
R.drop(columns=["aud_txt", "tit"]).to_csv("credito_resultado.csv", index=False)
