import unittest
from engine import AndroidSerial

class Bridge:
    def __init__(self, payload):
        self.payload = bytearray(payload)
        self.timeouts = []
        self.writes = []
    def readHex(self, count, timeout):
        self.timeouts.append(timeout)
        data = self.payload[:count]
        del self.payload[:count]
        return data.hex()
    def writeHex(self, data):
        self.writes.append(data)

class SerialTests(unittest.TestCase):
    def test_eight_byte_identity_idle(self):
        b = Bridge(bytes.fromhex('aa3036040005209d'))
        p = AndroidSerial(b)
        p.write(b'\x02')
        self.assertEqual(b''.join(p.read(1) for _ in range(12)), bytes.fromhex('aa3036040005209d'))
        self.assertEqual(b.timeouts, [1500]*8+[80])
        p.write(b'\x06')
        b.payload.extend(b'\x06')
        self.assertEqual(p.read(1), b'\x06')
        self.assertEqual(b.timeouts[-1],1500)
    def test_twelve_byte_identity(self):
        raw=bytes.fromhex('aa01013001360104000520dd')
        b=Bridge(raw)
        p=AndroidSerial(b)
        p.write(b'\x02')
        self.assertEqual(b''.join(p.read(1) for _ in range(12)),raw)
        self.assertEqual(b.timeouts, [1500]*8+[80]*4)
    def test_memory_block_timeout_not_shortened(self):
        b=Bridge(b'X\x1e\x80\x40')
        p=AndroidSerial(b)
        p.write(b'S\x1e\x80\x40')
        self.assertEqual(p.read(4), b'X\x1e\x80\x40')
        self.assertEqual(b.timeouts,[1500])
        with self.assertRaises(RuntimeError):
            p.write(b'X\x00\x00\x10'+b'\x00'*16)

if __name__=='__main__':
    unittest.main()