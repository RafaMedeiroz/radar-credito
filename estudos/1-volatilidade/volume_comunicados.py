import pandas as pd,numpy as np
r=lambda p:pd.read_csv('cvm/'+p,sep=';',encoding='latin1',dtype=str)
i=r('ipe_cia_aberta_2025/ipe_cia_aberta_2025.csv'); v=r('fca_cia_aberta_2025/fca_cia_aberta_valor_mobiliario_2025.csv')
L=set(v[v.Valor_Mobiliario.str.contains('Ações|Units',na=False)&v.Codigo_Negociacao.str.match(r'^[A-Z]{4}\d{1,2}$',na=False)&(v.Mercado=='Bolsa')&v.Data_Fim_Negociacao.isna()].CNPJ_Companhia)
c=i[i.Categoria.isin(['Fato Relevante','Comunicado ao Mercado'])&(i.Versao=='1')&i.CNPJ_Companhia.isin(L)]
act=np.array(sorted(L)); rng=np.random.default_rng(0)
days=[d for d in pd.bdate_range('2025-01-01','2025-12-31').strftime('%Y-%m-%d') if (c.Data_Entrega==d).sum()>0]
P=c.groupby(["Data_Entrega","CNPJ_Companhia"]).size().unstack(fill_value=0).reindex(index=days,columns=act,fill_value=0)
o=[]
for _ in range(2000):
    s=P[rng.choice(act,40,False)]; n=(s>0).sum(axis=1); o.append([s.values.sum(),n.median(),n.quantile(.9),n.max(),(n>4).mean(),(n>4).sum()])
print('listadas',len(L),'ativas',len(act),'docs',len(c),'dias',len(days)); print(pd.DataFrame(o,columns=['docs/ano','cias/dia med','p90','max','frac>4','dias>4']).describe().round(2).to_string())
d=r('dfp_cia_aberta_2024/dfp_cia_aberta_2024.csv'); print('LINK',d.LINK_DOC.iloc[0]); print(d[d.VERSAO=='1'].DT_REFER.str[:7].value_counts().head(3))
