"""Read-only inventory of the supported game executable. No network/process changes."""
import hashlib
import json
from pathlib import Path
import struct
import sys

EXPECTED = '39fed14186c343fdf7f7d87b6fa779247a715347084d9e14a2708a0d7bf951b9'

def pe_inventory(data):
    def u16(off): return struct.unpack_from('<H', data, off)[0]
    def u32(off): return struct.unpack_from('<I', data, off)[0]
    if data[:2] != b'MZ': raise ValueError('Not an MZ file')
    pe = u32(0x3c)
    if data[pe:pe+4] != b'PE\0\0': raise ValueError('Not a PE file')
    machine, count = u16(pe+4), u16(pe+6)
    size = u16(pe+20); opt = pe+24; magic = u16(opt)
    if magic not in (0x10b,0x20b) or not 0 < count <= 96: raise ValueError('Unsupported PE')
    dirs = 96 if magic == 0x10b else 112
    if size < dirs+16: raise ValueError('Truncated optional header')
    sections = []
    for n in range(count):
        pos = opt+size+n*40
        virtual_size, rva, raw_size, raw = struct.unpack_from('<IIII',data,pos+8)
        sections.append((rva,raw_size,raw))
    def offset(rva, length=1):
        for start, length_raw, raw in sections:
            if start <= rva and rva-start+length <= length_raw and raw+rva-start+length <= len(data):
                return raw+rva-start
        raise ValueError('Invalid RVA')
    imports = []
    if u32(opt+dirs-4) >= 2:
        irva, isize = struct.unpack_from('<II',data,opt+dirs+8)
        if irva and isize:
            for i in range(min(isize//20,4096)):
                desc = struct.unpack_from('<IIIII',data,offset(irva+i*20,20))
                if not any(desc): break
                name_rva = desc[3]
                chars = bytearray()
                for j in range(260):
                    c = data[offset(name_rva+j)]
                    if c == 0: break
                    chars.append(c)
                else: raise ValueError('Unterminated import name')
                name=chars.decode('ascii')
                if not name or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-+' for c in name):
                    raise ValueError('Unexpected import name')
                imports.append(name)
    return {'machine':hex(machine),'format':'PE32' if magic==0x10b else 'PE32+','static_imports':sorted(set(imports),key=str.lower)}

def audit(exe):
    exe=Path(exe)
    if exe.name.lower()!='darksiders2.exe': raise ValueError('Select Darksiders2.exe')
    data=exe.read_bytes(); digest=hashlib.sha256(data).hexdigest()
    if digest!=EXPECTED: raise ValueError('Original SHA-256 mismatch. Close game and recover v0.26 first.')
    result=pe_inventory(data)
    result.update({'sha256':digest,'root_dll_names':sorted(p.name for p in exe.parent.glob('*.dll') if p.is_file()),'root_config_names':sorted(p.name for p in exe.parent.iterdir() if p.is_file() and p.suffix.lower() in ('.ini','.cfg','.xml')), 'root_mod_directory_names':[p.name for p in exe.parent.iterdir() if p.is_dir() and p.name.lower() in ('mods','plugins','scripts','addons')], 'notes':'Static imports and filenames only. Not proof of a supported native plugin API.'})
    return result

def main(argv=None):
    args=list(sys.argv[1:] if argv is None else argv)
    exe=Path(args[0]) if args else Path(__file__).resolve().parent.parent/'Darksiders2.exe'
    result=audit(exe)
    print(json.dumps(result,indent=2,ensure_ascii=True))

if __name__=='__main__': main()
