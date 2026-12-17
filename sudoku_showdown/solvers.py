"""Deterministic solvers with optional replayable traces and common metrics."""
from dataclasses import dataclass, field
from time import perf_counter
from typing import Literal
from .model import Board


@dataclass(frozen=True)
class Step:
    kind: Literal['assign', 'unassign', 'eliminate']
    row: int
    column: int
    value: int
    reason: str
    depth: int = 0


@dataclass
class Metrics:
    elapsed_seconds: float = 0.0
    nodes: int = 0                 # Search assignments attempted (not recursive calls).
    backtracks: int = 0            # Assignments undone after a failed branch.
    max_depth: int = 0             # Number of simultaneous search assignments.
    rule_applications: int = 0     # Productive logic rule firings.
    eliminations: int = 0          # Candidate removals (including abandoned search branches).


@dataclass
class SolveResult:
    solver: str
    status: Literal['solved', 'unsolvable', 'stuck']
    board: Board
    metrics: Metrics
    steps: list[Step] = field(default_factory=list)
    candidates: dict[tuple[int, int], frozenset[int]] = field(default_factory=dict)
    trace_truncated: bool = False


class _Run:
    def __init__(self, board, name, trace, trace_limit):
        self.original = board
        self.name, self.trace = name, trace
        self.trace_limit = trace_limit
        self.trace_truncated = False
        self.n = board.size
        self.values = list(board.values)
        self.peers, self.units = board.peers, board.units
        self.metrics, self.steps = Metrics(), []

    def emit(self, kind, i, value, reason, depth=0):
        if self.trace:
            if self.trace_limit is not None and len(self.steps) >= self.trace_limit:
                self.trace_truncated = True
                return
            self.steps.append(Step(kind, i//self.n, i % self.n, value, reason, depth))

    def finish(self, status, start, domains=None):
        self.metrics.elapsed_seconds = perf_counter() - start
        board = Board(tuple(tuple(self.values[r*self.n:(r+1)*self.n]) for r in range(self.n)))
        if domains is None:
            domains = board.candidates()
        return SolveResult(self.name, status, board, self.metrics, self.steps,
                           {divmod(i, self.n): frozenset(d) for i, d in domains.items()},
                           self.trace_truncated)


def solve_backtracking(board: Board, *, trace: bool = True, trace_limit: int | None = None) -> SolveResult:
    """Row-major selection, ascending values, no forward checking; first solution only."""
    start = perf_counter()
    run = _Run(board, 'backtracking', trace, trace_limit)
    blanks = [i for i, v in enumerate(run.values) if not v]

    def search(depth):
        run.metrics.max_depth = max(run.metrics.max_depth, depth)
        if depth == len(blanks):
            return True
        i = blanks[depth]
        used = {run.values[j] for j in run.peers[i]}
        for value in range(1, run.n+1):
            if value in used:
                continue
            run.metrics.nodes += 1
            run.values[i] = value
            run.emit('assign', i, value, 'Row-major backtracking', depth+1)
            if search(depth+1):
                return True
            run.values[i] = 0
            run.metrics.backtracks += 1
            run.emit('unassign', i, value, 'Failed branch', depth+1)
        return False

    status = 'solved' if search(0) else 'unsolvable'
    return run.finish(status, start)


def solve_csp(board: Board, *, trace: bool = True, trace_limit: int | None = None) -> SolveResult:
    """MRV, dynamic degree tie-break, ascending values, and forward checking."""
    start = perf_counter()
    run = _Run(board, 'csp', trace, trace_limit)
    domains = board.candidates()

    def search(depth):
        run.metrics.max_depth = max(run.metrics.max_depth, depth)
        if not domains:
            return True
        i = min(domains, key=lambda k: (len(domains[k]),
                -sum(j in domains for j in run.peers[k]), k))
        choices = domains.pop(i)
        for value in sorted(choices):
            run.metrics.nodes += 1
            run.metrics.max_depth = max(run.metrics.max_depth, depth+1)
            run.values[i] = value
            run.emit('assign', i, value, 'MRV / degree; forward checking', depth+1)
            changed = []
            for j in run.peers[i]:
                if j in domains and value in domains[j]:
                    domains[j].remove(value)
                    changed.append(j)
            run.metrics.eliminations += len(changed)
            if all(domains[j] for j in domains) and search(depth+1):
                return True
            for j in changed:
                domains[j].add(value)
            run.values[i] = 0
            run.metrics.backtracks += 1
            run.emit('unassign', i, value, 'Failed branch; restore peer domains', depth+1)
        domains[i] = choices
        return False

    status = 'solved' if search(0) else 'unsolvable'
    return run.finish(status, start, domains)


def _deduction(domains, units, values, n):
    """Return one productive inference: (rule, assignments, removals)."""
    for i in sorted(domains):
        if len(domains[i]) == 1:
            return 'Naked single', [(i, next(iter(domains[i])))], []
    for unit in units:
        for value in range(1, n+1):
            places = [i for i in unit if i in domains and value in domains[i]]
            if len(places) == 1:
                return 'Hidden single', [(places[0], value)], []
    for unit in units:
        pairs = {}
        for i in unit:
            if i in domains and len(domains[i]) == 2:
                pairs.setdefault(tuple(sorted(domains[i])), []).append(i)
        for pair, cells in pairs.items():
            if len(cells) != 2:
                continue
            removals = [(i, v) for i in unit if i in domains and i not in cells
                        for v in pair if v in domains[i]]
            if removals:
                coords = ', '.join(f'r{i//n+1}c{i%n+1}' for i in cells)
                return f'Naked pair {pair} at {coords}', [], removals
    return None


def solve_logic(board: Board, *, trace: bool = True, trace_limit: int | None = None) -> SolveResult:
    """Sound, incomplete rule agent. Never guesses or falls back to search."""
    start = perf_counter()
    run = _Run(board, 'logic', trace, trace_limit)
    domains = board.candidates()
    while domains:
        # Detect empty domains and a missing digit with no legal location in a unit.
        contradiction = any(not d for d in domains.values())
        for unit in run.units:
            present = {run.values[i] for i in unit}
            for value in range(1, run.n+1):
                if value not in present and not any(value in domains.get(i, ()) for i in unit):
                    contradiction = True
        if contradiction:
            return run.finish('unsolvable', start, domains)
        deduction = _deduction(domains, run.units, run.values, run.n)
        if deduction is None:
            return run.finish('stuck', start, domains)
        reason, assignments, removals = deduction
        run.metrics.rule_applications += 1
        for i, value in assignments:
            run.values[i] = value
            del domains[i]
            run.emit('assign', i, value, reason)
            removals.extend((j, value) for j in run.peers[i]
                            if j in domains and value in domains[j])
        for i, value in removals:
            domains[i].remove(value)
            run.metrics.eliminations += 1
            run.emit('eliminate', i, value, reason)
    return run.finish('solved', start, domains)
