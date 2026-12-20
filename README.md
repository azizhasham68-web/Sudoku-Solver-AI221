# Sudoku Showdown · v09

Reconstructed demonstration milestone 9 of 9, assembled with AI assistance from the existing project. This sequence illustrates features and does not establish original development history.

## Animate automatically and support Pause, Resume, Stop and Show final results

Choose plain backtracking, compare, stop during playback, resume and skip to the final boards.

Python 3.10+ required. Run `python -m sudoku_showdown` and `python -m unittest discover -s tests -v` from this folder.

With Tkinter installed, run `python Start_Sudoku.pyw` or open the included Visual Studio project.

A Python implementation of the first stage of the project: a shared Sudoku
representation and three deterministic solvers. Python 3.10+; no third-party
packages required. Includes a Tkinter desktop interface. The full experimental benchmark is a future stage.

## Desktop interface

With Python and Tkinter installed, open `Start_Sudoku.pyw` (double-click on Windows
when `.pyw` files are associated with Python), or run `python -m sudoku_showdown.gui`.
The cloud demo uses the system Python/Tk 8.6 runtime for proper font rendering.

1. Choose an easy, challenge, 4×4 or 16×16 preset, or edit the input cells.
2. Click **Compare solvers**. After calculation, the recorded solving steps animate
   automatically side by side, starting from your input puzzle.
   Choose **Plain backtracking** from the search-method menu to compare the baseline.
3. **Pause** freezes the animation and changes to **Resume**. **One step** pauses
   and advances each solver once. **Show final results** skips the animation and
   displays the outcome immediately; during calculation it requests the final
   results as soon as they are ready. **Replay** starts over after the final results.
   The final-results button is disabled when the final results are already displayed.
4. **Clear grid** starts a custom puzzle of the selected size; **Reset to loaded
   puzzle** restores the selected preset. Changing the input invalidates old results.

Workers run in separate processes, so the window remains responsive. **Stop**
cancels pending calculations or freezes the current animation. Completed results
are retained; **Resume** continues a stopped animation. Replay speed changes only
the animation speed. Each worker has a 15-second wall-clock limit including startup
and result transfer; reaching that limit means no conclusion, not unsatisfiability.
GUI traces are limited to 20,000 events to bound replay storage. Solving continues after
the trace fills; truncated replay is labeled and the final board remains available.
Logic candidate eliminations are explained in the trace; the boards display placed
values, not full candidate lists. UI timings include trace capture and are illustrative,
not publication-quality benchmark results. No peak-memory results are claimed yet.

## Run

From this directory:

```sh
python -m sudoku_showdown
python -m sudoku_showdown --solver csp
python -m sudoku_showdown --solver logic --puzzle puzzle.json
python -m unittest discover -s tests -v
```

A puzzle JSON file is a matrix of integers, with 0 for blanks. For example:

```json
[[1,0,0,4],[0,4,1,0],[0,1,4,0],[4,0,0,1]]
```

The CLI runs without recording traces. Search on very sparse large puzzles can
be expensive; this initial core has no timeout or cancellation control.

## Python API

```python
from sudoku_showdown import Board, solve_backtracking, solve_csp, solve_logic

puzzle = Board([[1,0,0,4], [0,4,1,0], [0,1,4,0], [4,0,0,1]])
result = solve_csp(puzzle, trace=True)
print(result.status)
print(result.board)
print(result.metrics)
for step in result.steps:
    print(step)
```

`Board` copies its input into immutable tuples. It validates dimensions, integer
values, and duplicate givens. Side lengths must be perfect squares (4, 9 and 16
are supported, with 2x2, 3x3 and 4x4 boxes respectively). Values above 9 are ordinary
integers, not letter symbols. Invalid input raises `ValueError`; a locally valid
board can still have no completion.

Solvers never modify the input. They return `SolveResult` with:

- `status`: `solved`, `unsolvable`, or `stuck` (logic only).
- `board`: the solution or final partial board. Failed exhaustive searches restore
  the original board. Logic may retain valid deductions before a contradiction.
- `metrics`: elapsed seconds and operation counters.
- `steps`: optional ordered trace. Coordinates are **zero-based**.
- `candidates`: remaining domains, keyed by `(row, column)`.

The search solvers stop at the first solution. They do not check uniqueness.
`stuck` means the configured rules made no further progress, not that the puzzle
is impossible. Logic reports `unsolvable` only when it derives a contradiction;
it cannot detect every unsatisfiable puzzle.

## Algorithms

- **Plain backtracking** chooses the next blank in row-major order, tries legal
  digits in ascending order, and undoes failed assignments. No forward checking.
- **CSP** chooses the smallest domain (MRV), breaks ties by the largest number of
  unassigned peers (dynamic degree), then by cell index. It tries ascending digits,
  removes the chosen digit from unassigned peers, rejects empty domains, and
  restores every removal on backtracking.
- **Logic** maintains candidate facts and repeatedly applies naked singles,
  hidden singles, then naked pairs. After each productive rule it restarts the
  priority order. It never guesses. This is a Sudoku-specific inference engine,
  not a general propositional theorem prover. A naked pair requires exactly two
  cells with the same two candidates within one unit.

Search traces contain assignments and matching undo events, sufficient to replay
board states. CSP candidate changes are implicit: recompute candidates from the
current board during replay. Logic traces explicitly record candidate removals,
including peer removals following assignments. Rule explanations use human-readable
one-based cell names when identifying pairs.

## Measurement definitions

- `nodes`: legal search assignments attempted, including failed branches.
- `backtracks`: attempted assignments undone after failure.
- `max_depth`: maximum simultaneous search assignments, excluding givens.
- `rule_applications`: productive logic rule firings; candidate eliminations from
  a single naked pair count as one firing.
- `eliminations`: candidate removals by forward checking or logic, including
  removals in failed search branches. Initial candidate construction is excluded.
- `elapsed_seconds`: `perf_counter` duration including solver setup and optional
  trace capture, excluding input validation and final result formatting.

Disable traces for fair timing (`trace=False`). Peak memory measurement, repeated
runs, dataset licensing, and cross-device reports belong in a separate benchmark
harness. Trace storage can dominate memory and should not be confused with solver
working memory. These counters are descriptive; rule firings and search nodes
are different units of work.

## Files and validation

- `sudoku_showdown/model.py`: board validation, units, peers, candidates.
- `sudoku_showdown/solvers.py`: solvers, traces, results, counters.
- `sudoku_showdown/__main__.py`: runnable demonstration and JSON input.
- `tests/test_sudoku.py`: automated correctness checks.

Tests cover malformed inputs, unchanged inputs, solved boards and 4x4/9x9/16x16
completion, immediate contradictions, logic stalling on a hard 9x9 puzzle,
search trace replay, and individual rules. An independent exhaustive oracle
enumerates all 288 valid 4x4 solutions and checks 120 deterministic generated
partial boards: search satisfiability and solutions must match the oracle, and
logic deductions must preserve every compatible solution.

The included 9x9 examples are smoke tests, not the final licensed evaluation set.

`solvers.py` also accepts `trace_limit=N`; `SolveResult.trace_truncated` reports whether events were omitted. The default API limit is unlimited.
