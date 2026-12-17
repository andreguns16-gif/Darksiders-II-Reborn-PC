from pathlib import Path
import struct, hashlib, datetime, sys

DEFAULT = Path(r'D:\SteamLibrary\steamapps\common\Darksiders 2\Darksiders2.exe')
EXPECTED = '39fed14186c343fdf7f7d87b6fa779247a715347084d9e14a2708a0d7bf951b9'
TARGETS = {'SERVER_2012':0xED76B8,'SERVER_2011':0xED7A20,'THQ_ROOT':0xF712D8,'CLIENT_DS2':0xF717C0,'GDS_DOMAIN':0xD7BA6C,'PC_SERVICE':0xD7B2A0}

def u16(b,o): return struct.unpack_from('<H',b,o)[0]
def u32(b,o): return struct.unpack_from('<I',b,o)[0]
def hx(n): return f'0x{n:08X}'

class PE:
    def __init__(self,b):
        self.b=b
        p=u32(b,0x3c)
        if b[:2]!=b'MZ' or b[p:p+4]!=b'PE\0\0': raise ValueError('not a PE')
        if u16(b,p+4)!=0x14c: raise ValueError('not x86 PE')
        n=u16(b,p+6); size=u16(b,p+20); o=p+24
        if u16(b,o)!=0x10b or size<96: raise ValueError('not PE32')
        self.base=u32(b,o+28); self.sections=[]
        for i in range(n):
            q=o+size+40*i
            name=b[q:q+8].split(b'\0')[0].decode('ascii','replace')
            vs,va,rs,raw=struct.unpack_from('<IIII',b,q+8)
            flags=u32(b,q+36)
            if rs and raw+rs>len(b): raise ValueError('section outside file')
            self.sections.append((name,va,vs,raw,rs,flags))
        self.reloc=set()
        if u32(b,o+92)>5 and size>=144:
            rva,rs=struct.unpack_from('<II',b,o+96+5*8)
            if rva and rs:
                start=self.rva_to_off(rva)
                if start is not None:
                    end=min(start+rs,len(b)); q=start
                    while q+8<=end:
                        page,block=struct.unpack_from('<II',b,q)
                        if block<8 or block%2 or q+block>end: break
                        for k in range(q+8,q+block,2):
                            v=u16(b,k)
                            if v>>12==3: self.reloc.add(page+(v&0xfff))
                        q+=block
    def off_to_rva(self,o):
        for name,va,vs,raw,rs,flags in self.sections:
            if raw<=o<raw+rs: return va+o-raw
        return None
    def rva_to_off(self,rva):
        for name,va,vs,raw,rs,flags in self.sections:
            if va<=rva<va+rs: return raw+rva-va
        return None
    def refs(self,va):
        needle=struct.pack('<I',va)
        for name,rva,vs,raw,rs,flags in self.sections:
            if not rs: continue
            pos=raw
            while True:
                hit=self.b.find(needle,pos,raw+rs)
                if hit<0: break
                pos=hit+1; rr=rva+hit-raw
                yield (name,hit,rr,bool(flags&0x20000000),rr in self.reloc)

def run(path,log):
    b=path.read_bytes(); sha=hashlib.sha256(b).hexdigest()
    log('SHA256 '+sha)
    if sha!=EXPECTED: raise ValueError('SHA256 differs from verified original; restore or verify Steam files first')
    pe=PE(b); log('IMAGE_BASE '+hx(pe.base)); log('RELOC_HIGHLOW_COUNT '+str(len(pe.reloc)))
    for name,rva,vs,raw,rs,flags in pe.sections:
        log(f'SECTION {name} RVA={hx(rva)} RAW={hx(raw)} SIZE={rs} EXEC={bool(flags&0x20000000)}')
    for label,off in TARGETS.items():
        if label in ('SERVER_2012','SERVER_2011','THQ_ROOT','CLIENT_DS2') and not b[off:off+27].startswith(b'-----BEGIN CERTIFICATE-----'):
            raise ValueError('unexpected certificate marker '+label)
        rva=pe.off_to_rva(off)
        if rva is None: raise ValueError('unmapped target '+label)
        va=pe.base+rva; log(f'TARGET {label} FILE={hx(off)} RVA={hx(rva)} VA={hx(va)}')
        refs=list(pe.refs(va)); log(f'REF_COUNT {label} {len(refs)}')
        for name,hit,rr,exe,reloc in refs[:100]:
            log(f'REF {label} SECTION={name} FILE={hx(hit)} VA={hx(pe.base+rr)} EXEC={exe} RELOC={reloc}')
        # Look for possible references through a pointer stored in a data section.
        for name,hit,rr,exe,reloc in [x for x in refs if not x[3] and x[4]][:12]:
            second=[x for x in pe.refs(pe.base+rr) if x[3]]
            log(f'INDIRECT_COUNT {label} PTR_VA={hx(pe.base+rr)} {len(second)}')
            for s,h,r,e,rel in second[:30]:
                log(f'INDIRECT {label} PTR_VA={hx(pe.base+rr)} CODE_VA={hx(pe.base+r)} FILE={hx(h)} RELOC={rel}')
    log('END | raw address candidates only; no disassembly or runtime trust proof')

def main():
    path=Path(sys.argv[1]) if len(sys.argv)>1 else DEFAULT
    if not path.is_file(): path=Path(input('Caminho do Darksiders2.exe: ').strip().strip('"'))
    report=Path(__file__).resolve().parent / ('xref-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S')+'.txt')
    with report.open('w',encoding='utf-8') as f:
        def log(s): print(s); f.write(s+'\n'); f.flush()
        log('DS2 v0.12 | read-only PE32 address reference survey | no network or game writes')
        try: run(path,log)
        except Exception as e: log('ERROR '+str(e)); return 1
    print('Relatorio:',report); return 0

if __name__=='__main__': sys.exit(main())
