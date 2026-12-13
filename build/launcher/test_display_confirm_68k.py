"""Run the shipped confirmation executable with modeled Amiga library calls."""
import struct
import unittest
from pathlib import Path
from machine68k import Machine, CPUType, Register as R

ROOT = Path(__file__).resolve().parents[2]

class DisplayConfirmTests(unittest.TestCase):
    def run_confirmation(self, event=None, fail=None, lowlevel=True):
        data = (ROOT/'configs/Layers/Base/DH0/C/avs-display-confirm').read_bytes()
        words = list(struct.unpack('>'+str(len(data)//4)+'I', data))
        self.assertEqual(words[0], 0x3f3)
        self.assertEqual(words[6], 0x3e9)
        size = words[7]*4
        code = bytearray(data[32:32+size])
        base = 0x1000
        pos = 8+words[7]
        if words[pos] == 0x3ec:
            pos += 1
            while words[pos]:
                count, target = words[pos:pos+2]
                self.assertEqual(target, 0)
                pos += 2
                for offset in words[pos:pos+count]:
                    struct.pack_into('>I', code, offset, struct.unpack_from('>I', code, offset)[0]+base)
                pos += count
        m = Machine(CPUType.M68000, 2048)
        mem, cpu = m.mem, m.cpu
        execbase, dos, intuition, ll = 0x80000, 0x81000, 0x82000, 0x83000
        result = dict(polls=0, ticks=0, output='', closed=[], returned=False)
        try:
            mem.w_block(base, bytes(code))
            mem.w32(4, execbase)
            for lib, vectors in ((execbase, (-552,-414)), (dos,(-198,-60,-48)),
                                 (intuition,(-612,-606,-594,-600,-372,-72,-66)), (ll,(-30,-48))):
                for vector in vectors:
                    mem.w16(lib+vector, 0x4e75)
            mem.w32(0xa0000, 0xb0000)
            cpu.w_sp(0xa0000)
            cpu.w_sr(0x2700)
            def string(ptr):
                out = bytearray()
                while mem.r8(ptr):
                    out.append(mem.r8(ptr)); ptr += 1
                return out.decode()
            def hook(pc):
                if pc == 0xb0000:
                    result['returned'] = True
                    raise StopIteration
                if pc == execbase-552:
                    name = string(cpu.r32_reg(R.A1))
                    value = {'dos.library':dos, 'intuition.library':intuition, 'lowlevel.library':ll if lowlevel else 0}[name]
                    cpu.w32_reg(R.D0, value)
                elif pc == intuition-612:
                    ptr = cpu.r32_reg(R.A1)
                    self.assertEqual(mem.r32(ptr+4), 0xa9004)
                    cpu.w32_reg(R.D0, 0 if fail == 'screen' else 0x85000)
                elif pc == intuition-606:
                    self.assertEqual(mem.r32(cpu.r32_reg(R.A1)+4), 0x85000)
                    cpu.w32_reg(R.D0, 0 if fail == 'window' else 0x86000)
                elif pc == intuition-594:
                    self.assertEqual(cpu.r32_reg(R.A0), 0x86000)
                    cpu.w32_reg(R.D0, 0 if fail == 'request' else 0x87000)
                elif pc == intuition-600:
                    result['polls'] += 1
                    cpu.w32_reg(R.D0, 0 if event == 'mouse' and result['polls'] == 3 else 0xfffffffe)
                elif pc == ll-30:
                    pressed = event == 'button' and result['polls'] >= 3 or event == 'held'
                    value = 0x10400000 if pressed else 0x10000000
                    if event == 'mouse-port': value = 0x20400000
                    cpu.w32_reg(R.D0, value)
                elif pc == ll-48:
                    key = {'space':0x40, 'return':0x44, 'enter':0x43}.get(event, 0xffff)
                    cpu.w32_reg(R.D0, key if result['polls'] >= 3 else 0xffff)
                elif pc == dos-198:
                    result['ticks'] += cpu.r32_reg(R.D1)
                elif pc == dos-60:
                    cpu.w32_reg(R.D0, 1)
                elif pc == dos-48:
                    result['output'] += bytes(mem.r_block(cpu.r32_reg(R.D2),cpu.r32_reg(R.D3))).decode()
                elif pc in (intuition-372, intuition-72, intuition-66):
                    result['closed'].append(pc-intuition)
            cpu.set_instr_hook_callback(hook)
            cpu.w_pc(base)
            try: cpu.execute(5000000)
            except StopIteration: pass
            self.assertTrue(result['returned'])
            return result
        finally:
            m.cleanup()

    def test_timeout(self):
        r = self.run_confirmation()
        self.assertEqual(r['output'], '15\n')
        self.assertEqual(r['ticks'], 1500)
        self.assertEqual(r['closed'], [-372,-72,-66])

    def test_confirm_inputs(self):
        for event in ('mouse','button','space','return','enter'):
            with self.subTest(event=event):
                r = self.run_confirmation(event)
                self.assertEqual(r['output'], '31\n')
                self.assertEqual(r['closed'], [-372,-72,-66])

    def test_held_button_and_mouse_detection_do_not_confirm(self):
        for event in ('held','mouse-port'):
            self.assertEqual(self.run_confirmation(event)['output'], '15\n')

    def test_failures_clean_up(self):
        for failure, closed in (('screen',[]),('window',[-66]),('request',[-72,-66])):
            r = self.run_confirmation(fail=failure)
            self.assertEqual(r['output'], '15\n')
            self.assertEqual(r['closed'], closed)

    def test_missing_lowlevel_still_allows_mouse_and_timeout(self):
        self.assertEqual(self.run_confirmation('mouse', lowlevel=False)['output'], '31\n')
        self.assertEqual(self.run_confirmation(lowlevel=False)['output'], '15\n')

if __name__ == '__main__':
    unittest.main()
