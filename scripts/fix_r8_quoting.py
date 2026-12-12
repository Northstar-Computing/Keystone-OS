#!/usr/bin/env python3
# Fix quoting bugs in r8_patch.py via regex-free exact line surgery
p = "/home/z/my-project/scripts/r8_patch.py"
lines = open(p).read().split("\n")

def convert(start_marker, nlines):
    # find the marker line, then the following nlines belong to one plain-quoted old-string
    for i, l in enumerate(lines):
        if l == start_marker:
            # lines i+1 .. i+nlines are the multi-line plain string; stitch them
            block = lines[i+1:i+1+nlines]
            # first line starts with " and last ends with ",
            # replace opening " of first and closing " of last with ' '' '
            first = block[0]
            last = block[-1]
            if first.startswith('"') and last.rstrip().endswith('",'):
                new_first = "'" + first[1:]
                new_last = last.rstrip()[:-2] + "'',"
                block[0] = new_first
                block[-1] = new_last
                lines[i+1:i+1+nlines] = block
                return True
    return False

fixed = []
# R8-R2-6a: 'ok &= patch("doc/15-virtual-memory.md",' followed by 2 lines ("    Kernel, / }")
if convert('ok &= patch("doc/15-virtual-memory.md",', 2):
    fixed.append("R8-R2-6a")
# R8-R3-1a: 4-line old string
if convert('ok &= patch("doc/30-syscall-abi.md",', 4):
    fixed.append("R8-R3-1a")

open(p, "w").write("\n".join(lines))
print("fixed:", fixed)
