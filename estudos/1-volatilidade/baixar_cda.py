import sys,zipfile,io,csv,pandas as pd
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, "estudos"); from zip_remoto import R
def get(m):
    f=R(f'https://dados.cvm.gov.br/dados/FI/DOC/CDA/DADOS/cda_fi_{m}.zip'); z=zipfile.ZipFile(f)
    n=[x for x in z.namelist() if 'BLC_4' in x][0]
    d=pd.read_csv(z.open(n),sep=';',encoding='latin1',dtype=str,on_bad_lines='skip')
    if m=='202312': print(list(d.columns)); print(d.head(3).T)
    d.to_csv(f'cda/{m}.csv.gz',index=False)
    return m,len(d),f.got
ms=[f'{y}{mm:02d}' for y in(2024,2025) for mm in range(1,13)]+['202312']
with ThreadPoolExecutor(5) as ex:
    for r in ex.map(get,ms): print(r,flush=True)
