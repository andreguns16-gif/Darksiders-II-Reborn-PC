import struct
import unittest
from native_audit import pe_inventory

class AuditTests(unittest.TestCase):
    def test_pe32(self):
        d=bytearray(1024); d[:2]=b'MZ'; struct.pack_into('<I',d,0x3c,0x80)
        d[0x80:0x84]=b'PE\0\0'; struct.pack_into('<HH',d,0x84,0x14c,1); struct.pack_into('<H',d,0x94,224)
        opt=0x98; struct.pack_into('<H',d,opt,0x10b); struct.pack_into('<I',d,opt+92,16)
        struct.pack_into('<II',d,opt+104,0x1000,40)
        section=opt+224; struct.pack_into('<IIII',d,section+8,512,0x1000,512,512)
        struct.pack_into('<IIIII',d,512,0,0,0,0x1050,0); d[592:605]=b'example.dll\0\0'
        self.assertEqual(pe_inventory(d)['static_imports'],['example.dll'])
        self.assertEqual(pe_inventory(d)['format'],'PE32')
        struct.pack_into('<I',d,524,0xffffffff)
        with self.assertRaises(ValueError): pe_inventory(d)
    def test_invalid(self):
        with self.assertRaises(ValueError): pe_inventory(b'not pe')

if __name__=='__main__': unittest.main()
