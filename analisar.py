from pathlib import Path
import datetime, hashlib, struct, sys
from pe_reader import PE, DEFAULT, EXPECTED, TARGETS, hx

# Only short executable-code windows, not certificate bodies or process memory.
def survey(pe, log):
    b = pe.b
    windows = []
    def add_window(hit, label, before=256, after=384):
        for name, rva, vs, raw, rs, flags in pe.sections:
            if raw <= hit < raw+rs and flags & 0x20000000:
                start=max(raw,hit-before); end=min(raw+rs,hit+after)
                windows.append((start,end,label)); return
    def code_refs(va):
        return [x for x in pe.refs(va) if x[3]]
    for label, off in TARGETS.items():
        rr=pe.off_to_rva(off)
        if rr is None: raise ValueError('unmapped '+label)
        va=pe.base+rr
        refs=list(pe.refs(va))
        log(f'TARGET {label} VA={hx(va)} RAW_REFS={len(refs)}')
        for name,hit,rva,executable,reloc in refs[:30]:
            refva=pe.base+rva
            log(f'REF {label} VA={hx(refva)} FILE={hx(hit)} SECTION={name} RELOC={reloc}')
            if executable:
                add_window(hit,label)
            elif label.startswith('SERVER_'):
                # Addresses of pointer slots themselves can be embedded in code,
                # even in a fixed-base executable with no relocation table.
                for delta in (0,-4,4,-8,8,-12,12,-16,16):
                    slot=refva+delta
                    if pe.rva_to_off(slot-pe.base) is None: continue
                    hits=code_refs(slot)
                    log(f'SLOT_CANDIDATE {label} VA={hx(slot)} DELTA={delta:+d} CODE_REFS={len(hits)}')
                    for s,h,r,e,rel in hits[:12]:
                        log(f'INDIRECT_CANDIDATE {label} SLOT={hx(slot)} CODE_VA={hx(pe.base+r)} FILE={hx(h)}')
                        add_window(h,label+' indirect',96,160)
    # Merge overlapping windows; preserve labels and file-to-VA mapping.
    merged=[]
    for start,end,label in sorted(windows):
        if merged and start<=merged[-1][1]:
            a,z,labels=merged[-1]; merged[-1]=(a,max(z,end),labels|{label})
        else: merged.append((start,end,{label}))
    log(f'WINDOW_COUNT {len(merged)}')
    for i,(start,end,labels) in enumerate(merged[:60],1):
        va=pe.base+pe.off_to_rva(start)
        log(f'WINDOW {i} FILE={hx(start)} VA={hx(va)} SIZE={end-start} LABELS={",".join(sorted(labels))}')
        for off in range(start,end,16):
            log(f'{hx(pe.base+pe.off_to_rva(off))} {b[off:min(off+16,end)].hex(" ")}')
        log('END_WINDOW')
    if len(merged)>60: log('WINDOWS_TRUNCATED')
    log('END | candidate addresses and raw code only; no runtime trust proof; no executable modifications')


def main():
    path=Path(sys.argv[1]) if len(sys.argv)>1 else DEFAULT
    if not path.is_file():
        path=Path(input('Caminho do Darksiders2.exe: ').strip().strip('"'))
    report=Path(__file__).resolve().parent / ('code-context-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S')+'.txt')
    with report.open('w',encoding='utf-8') as f:
        def log(s):
            f.write(s+'\n'); f.flush()
            if not s.startswith('0x'): print(s)
        log('DS2 v0.13 | read-only x86 code-context survey | no network, process memory or game writes')
        try:
            b=path.read_bytes(); sha=hashlib.sha256(b).hexdigest(); log('SHA256 '+sha)
            if sha!=EXPECTED: raise ValueError('Executavel diferente do original verificado. Restaure antes de continuar.')
            survey(PE(b),log)
        except Exception as e:
            log('ERROR '+str(e)); print('Relatorio:',report); return 1
    print('Relatorio:',report); return 0

if __name__=='__main__': sys.exit(main())
