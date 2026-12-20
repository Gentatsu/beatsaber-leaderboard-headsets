"""Count-only: eligible switchers if unrated maps counted towards the 54 a side. Not a registered step. Never opens `outcome`."""

import sys

import eligible as E


def sides(rows):
    n = [0, 0]
    for _, rel, _ in rows:
        n[rel >= 0] += 1
    return n


E.sides = sides
E.placebo = lambda pid, att: (None, [])
E.main(sys.argv[1], sys.argv[2])
