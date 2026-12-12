#!/usr/bin/env python3
# Convert the remaining plain multi-line NEW string in r10_pieceB.py to triple-quoted
p = "/home/z/my-project/scripts/r10_pieceB.py"
lines = open(p).read().split("\n")

# Locate the patch call for doc/80-security.md with the SecEvent new-string:
# first line of the NEW string is line 53 (index 52): starts with `"   // class (verify-fail`
start = None
for i, l in enumerate(lines):
    if l.startswith('"') and "// class (verify-fail, revoke, oom-kill," in l:
        start = i; break
if start is None:
    print("not found"); raise SystemExit(1)

# find the end: a line ending with `",` after start
end = start
while not lines[end].rstrip().endswith('",'):
    end += 1

# stitch: opening '  '''   closing '''
block = lines[start:end+1]
first = block[0]
last = block[-1].rstrip()
new_first = "'''" + first[1:]
new_last = last[:-2] + "''',"
block[0] = new_first
block[-1] = new_last
lines[start:end+1] = block
open(p, "w").write("\n".join(lines))
print(f"stitched lines {start+1}..{end+1}")
