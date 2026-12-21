import glob, re, warnings
import numpy as np, pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.neural_network import MLPClassifier
from sklearn.preprocessing import StandardScaler
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.decomposition import TruncatedSVD
warnings.filterwarnings("ignore")
rd = lambda p: pd.read_csv("cvm/" + p, sep=";", encoding="latin1", dtype=str)

# 1) preços de fim de mês a partir das carteiras dos fundos
fr = []
for f in sorted(glob.glob("cda/*.csv.gz")):
    d = pd.read_csv(f, dtype=str, usecols=["DT_COMPTC", "TP_APLIC", "CD_ATIVO", "QT_POS_FINAL", "VL_MERC_POS_FINAL", "CNPJ_FUNDO_CLASSE"])
    d = d[d.TP_APLIC.str.startswith("A", na=False)]
    q = pd.to_numeric(d.QT_POS_FINAL, errors="coerce"); v = pd.to_numeric(d.VL_MERC_POS_FINAL, errors="coerce")
    d = d.assign(p=v / q)[(q > 0) & (v > 0)]
    g = d.groupby("CD_ATIVO").agg(p=("p", "median"), nf=("CNPJ_FUNDO_CLASSE", "nunique"),
                                  lo=("p", lambda s: s.quantile(.25)), hi=("p", lambda s: s.quantile(.75)))
    g["m"] = int(d.DT_COMPTC.iloc[0][:4])*12+int(d.DT_COMPTC.iloc[0][5:7])-1; fr.append(g.reset_index())
P = pd.concat(fr)
P = P[(P.nf >= 3) & ((P.hi / P.lo) < 1.02)]
print("linhas de preço", len(P), "tickers", P.CD_ATIVO.nunique())

# 2) ticker -> empresa (um ticker por empresa: o mais presente em fundos)
v = pd.concat([rd(f"fca_cia_aberta_{y}/fca_cia_aberta_valor_mobiliario_{y}.csv") for y in (2024, 2025)])
v = v[v.Valor_Mobiliario.str.contains("Ações|Units", na=False) & (v.Mercado == "Bolsa")]
t2c = v.dropna(subset=["Codigo_Negociacao"]).drop_duplicates("Codigo_Negociacao").set_index("Codigo_Negociacao").CNPJ_Companhia
P = P[P.CD_ATIVO.isin(t2c.index)].assign(c=lambda x: x.CD_ATIVO.map(t2c))
best = P.groupby(["c", "CD_ATIVO"]).nf.sum().reset_index().sort_values("nf").drop_duplicates("c", keep="last")
P = P.merge(best[["c", "CD_ATIVO"]]).sort_values(["c", "m"])
P["r"] = np.log(P.p).groupby(P.c).diff()
P.loc[P.m.diff().ne(1) & P.c.eq(P.c.shift()), "r"] = np.nan  # mês faltando: sem retorno

# 3) comunicados (IPE), só o que foi entregue até o fim do mês
i = pd.concat([rd(f"ipe_cia_aberta_{y}/ipe_cia_aberta_{y}.csv") for y in (2024, 2025)])
i["m"] = i.Data_Entrega.str[:4].astype(int)*12+i.Data_Entrega.str[5:7].astype(int)-1
i["Assunto"] = i.Assunto.fillna("")
ev = i[i.Assunto.str.contains(r"(?i)desdobr|grupament|bonifica|inplit|split", regex=True)]
evm = set(zip(ev.CNPJ_Companhia, ev.m)) | set(zip(ev.CNPJ_Companhia, ev.m + 1)) | set(zip(ev.CNPJ_Companhia, ev.m + 2))
bad = P.apply(lambda x: abs(x.r) > 0.4 and (x.c, x.m) in evm, axis=1) if len(P) else []
print("retornos excluídos por desdobramento/grupamento", int(np.sum(bad)))
P.loc[bad, "r"] = np.nan
fc = i[i.Categoria.isin(["Fato Relevante", "Comunicado ao Mercado"]) & (i.Versao == "1")]
agg = fc.groupby(["CNPJ_Companhia", "m"]).agg(
    n_fr=("Categoria", lambda s: (s == "Fato Relevante").sum()),
    n_cm=("Categoria", lambda s: (s == "Comunicado ao Mercado").sum()),
    txt=("Assunto", " | ".join)).reset_index().rename(columns={"CNPJ_Companhia": "c"})
re_ = i[i.Tipo_Apresentacao.str.startswith("RE", na=False)].groupby(["CNPJ_Companhia", "m"]).size().rename("n_re").reset_index().rename(columns={"CNPJ_Companhia": "c"})

# 4) tabela de decisão: características no fim do mês m, alvo no mês m+1
X = P[["c", "m", "r"]].copy()
X["vol6"] = X.groupby("c").r.transform(lambda s: s.rolling(6, min_periods=4).std())
X["absr"] = X.r.abs()
X["y_r"] = X.groupby("c").r.shift(-1).abs()
X.loc[X.groupby("c").m.shift(-1).ne(X.m + 1), "y_r"] = np.nan
X = X.merge(agg, how="left").merge(re_, how="left")
X[["n_fr", "n_cm", "n_re"]] = X[["n_fr", "n_cm", "n_re"]].fillna(0); X["txt"] = X.txt.fillna("")
X = X.dropna(subset=["vol6", "absr", "y_r"])
X["y"] = X.groupby("m").y_r.transform(lambda s: s >= s.quantile(.8)).astype(int)
num = ["vol6", "absr", "n_fr", "n_cm", "n_re"]
X[["n_fr", "n_cm", "n_re"]] = np.log1p(X[["n_fr", "n_cm", "n_re"]])
months = sorted(X.m.unique()); print("meses de decisão", f"{months[0]//12}-{months[0]%12+1}", "a", f"{months[-1]//12}-{months[-1]%12+1}", "| empresas por mês (mediana)", int(X.groupby("m").size().median()))

def recall(df, score):
    k = int(np.ceil(.2 * len(df))); top = df.assign(s=score).sort_values("s", ascending=False).head(k)
    return top.y.sum() / max(df.y.sum(), 1)

rows = []; rng = np.random.default_rng(0)
for m in months:
    te = X[X.m == m]; tr = X[X.m < m]
    if tr.m.nunique() < 3: continue
    res = {"m": f"{m//12}-{m%12+1:02d}", "n": len(te), "sem priorização": np.mean([recall(te, rng.random(len(te))) for _ in range(200)]),
           "só comunicados": recall(te, te.n_fr * 10 + te.n_cm + rng.random(len(te)) * 1e-3),
           "volatilidade 6m": recall(te, te.vol6.values)}
    sc = StandardScaler().fit(tr[num]); a, b = sc.transform(tr[num]), sc.transform(te[num])
    res["logística"] = recall(te, LogisticRegression(max_iter=500).fit(a, tr.y).predict_proba(b)[:, 1])
    tf = TfidfVectorizer(min_df=3, ngram_range=(1, 2), strip_accents="unicode").fit(tr.txt)
    svd = TruncatedSVD(16, random_state=0).fit(tf.transform(tr.txt))
    A = np.hstack([a, svd.transform(tf.transform(tr.txt))]); B = np.hstack([b, svd.transform(tf.transform(te.txt))])
    ps = np.mean([MLPClassifier((16,), alpha=1e-2, max_iter=600, early_stopping=True, random_state=s).fit(A, tr.y).predict_proba(B)[:, 1] for s in range(5)], axis=0)
    res["rede neural + títulos"] = recall(te, ps)
    rows.append(res)
R = pd.DataFrame(rows); R["fase"] = np.where(R.m < "2025-01", "ajuste", "teste")
cols = ["sem priorização", "só comunicados", "volatilidade 6m", "logística", "rede neural + títulos"]
print(R.round(3).to_string())
print(R.groupby("fase")[cols].mean().round(3).to_string())
T = R[R.fase == "teste"]
for c in ["logística", "rede neural + títulos", "só comunicados", "sem priorização"]:
    dlt = (T[c] - T["volatilidade 6m"]).values
    bs = [rng.choice(dlt, len(dlt)).mean() for _ in range(5000)]
    print(f"{c} - volatilidade 6m: {dlt.mean():+.3f}  IC95 [{np.percentile(bs,2.5):+.3f}, {np.percentile(bs,97.5):+.3f}]  meses {len(dlt)}")
bs = [rng.choice((T["volatilidade 6m"] - T["sem priorização"]).values, len(T)).mean() for _ in range(5000)]
print(f"volatilidade 6m - sem priorização: IC95 [{np.percentile(bs,2.5):+.3f}, {np.percentile(bs,97.5):+.3f}]")
R.to_csv("resultado_teste.csv", index=False)
