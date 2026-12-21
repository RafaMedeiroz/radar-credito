import urllib.request as u,io,zipfile
class R(io.RawIOBase):
    def __init__(s,url): s.url=url; s.p=0; s.n=int(u.urlopen(u.Request(url,method='HEAD'),timeout=60).headers['Content-Length']); s.got=0
    def seekable(s):return True
    def readable(s):return True
    def tell(s):return s.p
    def seek(s,o,w=0): s.p=o if w==0 else s.p+o if w==1 else s.n+o; return s.p
    def read(s,k=-1):
        if k<0:k=s.n-s.p
        if k==0:return b''
        b=u.urlopen(u.Request(s.url,headers={'Range':f'bytes={s.p}-{s.p+k-1}'}),timeout=120); assert b.status==206; b=b.read(); s.p+=len(b); s.got+=len(b); return b
if __name__=='__main__':
    for m in('202312','202501'):
        f=R(f'https://dados.cvm.gov.br/dados/FI/DOC/CDA/DADOS/cda_fi_{m}.zip')
        for x in zipfile.ZipFile(f).infolist(): print(m,x.filename,x.compress_size,x.file_size)
        print('bytes lidos',f.got)
