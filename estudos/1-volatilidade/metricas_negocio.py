import numpy as np, pandas as pd
src = open("estudos/1-volatilidade/viabilidade.py", encoding="utf-8").read().split("def recall")[0]
exec(src)
X = X.copy()
X["r_next"] = X.groupby("c").r.shift(-1)  # recomputado abaixo com segurança
P2 = P[["c", "m", "r"]].copy(); P2["m"] = P2["m"] - 1
X = X.drop(columns="r_next").merge(P2.rename(columns={"r": "r_next"}), on=["c", "m"], how="left")
X["vol3"] = X.groupby("c").r.transform(lambda s: s.rolling(3, min_periods=3).std())
X["vol12"] = X.groupby("c").r.transform(lambda s: s.rolling(12, min_periods=9).std())
rng = np.random.default_rng(1)
T = X[X.m >= 2025 * 12]  # decisões de 2025
print("decisões de teste", T.m.nunique(), "linhas", len(T), "| r_next igual a y_r:", np.allclose(T.r_next.abs(), T.y_r))

def topk(df, s, frac=.2):
    k = int(np.ceil(frac * len(df))); return df.assign(s=s).sort_values("s", ascending=False).head(k)

out = []
for m, g in T.groupby("m"):
    g = g.copy(); g["drop"] = (g.r_next <= g.r_next.quantile(.1)).astype(int)
    tot = g.y_r.sum(); row = {}
    for name, s in {"sorteio": None, "vol6": g.vol6, "vol3": g.vol3, "vol12": g.vol12, "|r| do mês": g.absr}.items():
        if s is None:
            reps = [topk(g, rng.random(len(g))) for _ in range(300)]
            row[name + " cobre oscilação"] = np.mean([t.y_r.sum() / tot for t in reps])
            row[name + " quedas"] = np.mean([t["drop"].sum() / g["drop"].sum() for t in reps])
            row[name + " recall"] = np.mean([t.y.sum() / g.y.sum() for t in reps])
            continue
        s = s.fillna(s.median()); t = topk(g, s.values)
        row[name + " cobre oscilação"] = t.y_r.sum() / tot
        row[name + " quedas"] = t["drop"].sum() / g["drop"].sum()
        row[name + " recall"] = t.y.sum() / g.y.sum()
    out.append(row)
R = pd.DataFrame(out).mean().round(3)
for k in ["recall", "cobre oscilação", "quedas"]:
    print(k, R[[c for c in R.index if c.endswith(k)]].to_dict())

# O comunicado acrescenta algo além da volatilidade? acerto por quintil de vol, com e sem fato relevante no mês
T = T.assign(q=T.groupby("m").vol6.transform(lambda s: pd.qcut(s.rank(method="first"), 5, labels=False)), fr=(T.n_fr > 0))
print(T.groupby(["q", "fr"]).y.agg(["mean", "size"]).unstack().round(3).to_string())
# curva de cobertura: revisando k% da lista por vol6, quanto dos grandes movimentos é achado
for f in (.1, .2, .3, .5):
    a = np.mean([topk(g, g.vol6.values, f).y.sum() / g.y.sum() for _, g in T.groupby("m")])
    print(f"revisar {int(f*100)}% -> acha {a:.1%} (sorteio {f:.0%})")
# carteira de 40: quantas das 8 maiores oscilações caem nas 8 primeiras
res = []
for _, g in T.groupby("m"):
    for _ in range(300):
        s = g.sample(40, random_state=int(rng.integers(1e9)))
        big = set(s.nlargest(8, "y_r").c); top = set(s.nlargest(8, "vol6").c)
        res.append(len(big & top))
print("carteira 40: das 8 maiores, achadas nas 8 primeiras por vol6:", np.mean(res).round(2), "| sorteio 1,6")
