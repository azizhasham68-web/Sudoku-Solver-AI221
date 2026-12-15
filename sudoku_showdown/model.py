"""Immutable Sudoku input and shared row/column/box topology."""
from dataclasses import dataclass
from math import isqrt


@dataclass(frozen=True)
class Board:
    """Square Sudoku with square boxes; 0 denotes a blank, coordinates are zero-based."""
    grid: tuple[tuple[int, ...], ...]

    def __post_init__(self):
        grid = tuple(tuple(row) for row in self.grid)
        object.__setattr__(self, 'grid', grid)
        n = len(grid)
        if n < 1 or isqrt(n) ** 2 != n or any(len(row) != n for row in grid):
            raise ValueError('Board must be square with a perfect-square side length.')
        if any(type(v) is not int or not 0 <= v <= n for row in grid for v in row):
            raise ValueError(f'Cells must be integers from 0 to {n}.')
        values = self.values
        for unit in self.units:
            filled = [values[i] for i in unit if values[i]]
            if len(set(filled)) != len(filled):
                raise ValueError('Duplicate givens in a row, column, or box.')

    @property
    def size(self):
        return len(self.grid)

    @property
    def values(self):
        return tuple(v for row in self.grid for v in row)

    @property
    def units(self):
        n, b = self.size, isqrt(self.size)
        rows = [tuple(r*n+c for c in range(n)) for r in range(n)]
        cols = [tuple(r*n+c for r in range(n)) for c in range(n)]
        boxes = [tuple((r+dr)*n+c+dc for dr in range(b) for dc in range(b))
                 for r in range(0, n, b) for c in range(0, n, b)]
        return tuple(rows + cols + boxes)

    @property
    def peers(self):
        peers = [set() for _ in self.values]
        for unit in self.units:
            for i in unit:
                peers[i].update(unit)
                peers[i].discard(i)
        return tuple(tuple(sorted(p)) for p in peers)

    def candidates(self):
        values, peers = self.values, self.peers
        digits = set(range(1, self.size+1))
        return {i: digits - {values[j] for j in peers[i]} for i, v in enumerate(values) if not v}

    @property
    def solved(self):
        # Construction has already validated every constraint.
        return all(self.values)

    def __str__(self):
        width = len(str(self.size))
        return '\n'.join(' '.join(str(v).rjust(width) if v else '.'.rjust(width)
                                  for v in row) for row in self.grid)
