"""The four climb-step sites: synthetic instruction words and their asserted patches.

No game files and no real NSO: a SimpleNamespace holds made-up instruction words at each site,
and game_sites.Main locates them in a made-up text section. The words and masked patterns are
the ones recorded in .agent-docs/recon/climb-guest-findings.md for 1.9.0.
"""
import struct
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import game_sites as gs
import patches

BASE = 0x70011d7000  # a made-up module base; all four sites fit in its 0x1000-byte .text
# (name, address, word, disassembly, (fp destination register, fp step register), masked pattern words)
# c->v[N] is the FP register file indexed by register number, so the patch must touch the fmul's own operands.
SITES = (
    ('climb_step_z', 0x70011d7a74, 0x1e250863, 'fmul s3, s3, s5', (3, 5),
     ('1e250863', '1e250884', '1e211c61', '1e221c82', '14000000/fc000000',
      'bd414101', '1e243821', 'bd414902')),
    ('climb_step_x', 0x70011d7a78, 0x1e250884, 'fmul s4, s4, s5', (4, 5),
     ('1e250884', '1e211c61', '1e221c82', '14000000/fc000000', 'bd414101',
      '1e243821', 'bd414902', '1e263842')),
    ('climb_step_z2', 0x70011d7aa8, 0x1e230821, 'fmul s1, s1, s3', (1, 3),
     ('1e230821', '1e230842', '4ea41c9f', '4ea61cca', '14000000/fc000000')),
    ('climb_step_x2', 0x70011d7aac, 0x1e230842, 'fmul s2, s2, s3', (2, 3),
     ('1e230842', '4ea41c9f', '4ea61cca', '14000000/fc000000')),
)
checks = 0


def check(cond, what):
    global checks
    if not cond:
        sys.exit(f"FAIL: {what}")
    checks += 1


image = bytearray(0x1000)  # NOPs, except for the four exact patterns
for _, start, _, _, _, words in SITES:
    struct.pack_into(f'<{len(words)}I', image, start - BASE,
                     *(int(t.partition('/')[0], 16) for t in words))
nso = SimpleNamespace(image=bytes(image), text=(0, 0x1000))
main = gs.Main(nso, BASE)


def patched(name, target, word):
    """Run the registered patch against the synthetic module with `word` at the fmul."""
    data = bytearray(nso.image)
    struct.pack_into('<I', data, target - BASE, word)
    gen = SimpleNamespace(base=BASE, nso=SimpleNamespace(image=bytes(data)))
    return patches.PATCHES[name](gen, target)


for name, target, word, insn, regs, words in SITES:
    site = next(s for s in gs.SITES if s.name == name)
    check(site.kind == 'code', f'{name}: code site')
    check(site.pattern == ' '.join(words), f'{name}: registered pattern')
    check(int(words[0], 16) == word, f'{name}: the site starts at the asserted word')
    check(site.at == 0, f'{name}: the fmul is the first word')
    check(main.locate(site) == (target, 1), f'{name}: pattern finds one instruction at {target:#x}')
    check(gs.KNOWN["1.9.0"][name] == target, f'{name}: 1.9.0 address')
    check(name in patches.PATCHES, f'{name}: patch is registered')

    code = patched(name, target, word)
    check('extern float rt_climb_step(float, float);' in code, f'{name}: helper declaration')
    check(code.count('rt_climb_step') == 2, f'{name}: only the rt_climb_step declaration and call')
    vreg, sreg = regs
    check(f'(uint32_t)c->v[{vreg}]' in code and f'(uint32_t)c->v[{sreg}]' in code and f'c->v[{vreg}] = v.u' in code,
          f'{name}: v{vreg} in, v{sreg} in, result in v{vreg}')
    check('c->sp' not in code and 'c->x[' not in code, f'{name}: no integer register or stack change')
    check(f'/* {target:#x}: {insn}' in code, f'{name}: replaced word is documented')

    other = next(w for _, _, w, _, _, _ in SITES if w != word)
    for bad in (word ^ 1, 0xd503201f, other):  # one bit off / nop / another site's word
        try:
            patched(name, target, bad)
        except AssertionError:
            checks += 1
        else:
            sys.exit(f"FAIL: {name}: accepted wrong word {bad:#x}")

print(f"ok: {checks} checks")
