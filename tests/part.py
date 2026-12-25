"""Run one part of the tests, so that several computers can share them (.github/workflows/tests.yml does):

    python -m tests.part 2 6 -v         the second of six parts

Each file of tests is in one part. They're shared out by how long the files are, so the parts take about as long."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))


def parts(n: int) -> list[list[str]]:
    """The files of tests in n parts, by their modules' names: each, the longest first, goes to the part that has least."""
    size = {f"tests.{f[:-3]}": os.path.getsize(os.path.join(HERE, f)) for f in os.listdir(HERE)
            if f.startswith("test_") and f.endswith(".py")}
    out: list[list[str]] = [[] for _ in range(n)]
    for name in sorted(size, key=lambda x: (-size[x], x)):
        min(out, key=lambda its: sum(size[x] for x in its)).append(name)
    return out


if __name__ == "__main__":
    at, of = int(sys.argv[1]), int(sys.argv[2])
    if not 1 <= at <= of:
        sys.exit("Which part, of how many? For example: python -m tests.part 2 6")
    unittest.main(module=None, argv=["python -m unittest", *parts(of)[at - 1], *sys.argv[3:]])
