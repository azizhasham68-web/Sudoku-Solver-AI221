import unittest
from sudoku_showdown import Board, solve_backtracking, solve_csp, solve_logic
from sudoku_showdown.__main__ import EXAMPLE
from sudoku_showdown.solvers import _deduction

SOLVERS = (solve_backtracking, solve_csp, solve_logic,)


def complete(n):
    b = int(n ** .5)
    return [[(r*b+r//b+c) % n+1 for c in range(n)] for r in range(n)]


class SudokuTests(unittest.TestCase):
    def assert_solution(self, original, result):
        self.assertEqual(result.status, 'solved')
        n = original.size
        for unit in original.units:
            self.assertEqual({result.board.values[i] for i in unit}, set(range(1, n+1)))
        for before, after in zip(original.values, result.board.values):
            if before:
                self.assertEqual(before, after)

    def test_trace_limit_does_not_change_solution(self):
        board = Board(EXAMPLE)
        for solve in SOLVERS:
            result = solve(board, trace_limit=3)
            self.assert_solution(board, result)
            self.assertEqual(len(result.steps), 3)
            self.assertTrue(result.trace_truncated)
            quiet = solve(board, trace=False, trace_limit=3)
            self.assertFalse(quiet.trace_truncated)
            self.assertEqual(quiet.steps, [])

    def test_input_validation(self):
        for grid in ([], [[0]*3]*3, [[0]*4]*3, [[True]], [[1.0]], [[2]],
                     [[1,1,0,0],[0]*4,[0]*4,[0]*4],
                     [[1,0,0,0],[1,0,0,0],[0]*4,[0]*4],
                     [[1,0,0,0],[0,1,0,0],[0]*4,[0]*4]):
            with self.subTest(grid=grid), self.assertRaises(ValueError):
                Board(grid)

    def test_board_is_detached_from_input(self):
        grid = complete(4)
        board = Board(grid)
        grid[0][0] = 0
        self.assertEqual(board.grid[0][0], 1)
        self.assertEqual(len(Board(EXAMPLE).peers[40]), 20)

    def test_easy_and_no_mutation(self):
        board = Board(EXAMPLE)
        original = board.values
        for solve in SOLVERS:
            result = solve(board)
            self.assert_solution(board, result)
            self.assertEqual(board.values, original)
            self.assertGreaterEqual(result.metrics.elapsed_seconds, 0)
            self.assertTrue(result.steps)

    def test_sizes_and_already_solved(self):
        for n in (1, 4, 9, 16):
            for solve in SOLVERS:
                grid = complete(n)
                board = Board(grid)
                result = solve(board)
                self.assert_solution(board, result)
                self.assertEqual(result.metrics.nodes, 0)
                self.assertEqual(result.steps, [])
                for i in range(n):
                    grid[i][i] = 0
                self.assert_solution(Board(grid), solve(Board(grid)))

    def test_stuck_is_not_unsolvable(self):
        board = Board([[0]*4 for _ in range(4)])
        result = solve_logic(board)
        self.assertEqual(result.status, 'stuck')
        self.assertEqual(result.metrics.nodes, 0)
        self.assertEqual(result.steps, [])
        for solve in SOLVERS[:2]:
            self.assert_solution(board, solve(board))

    def test_hard_logic_stalls_csp_solves(self):
        rows = ['100007090', '030020008', '009600500', '005300900', '010080002',
                '600004000', '300000010', '040000007', '007000300']
        board = Board([[int(c) for c in row] for row in rows])
        self.assertEqual(solve_logic(board).status, 'stuck')
        result = solve_csp(board)
        self.assert_solution(board, result)
        self.assertGreater(result.metrics.backtracks, 0)
        values = list(board.values)
        for step in result.steps:
            i = step.row*9+step.column
            if step.kind == 'assign':
                self.assertEqual(values[i], 0)
                self.assertNotIn(step.value, [values[j] for j in board.peers[i]])
                values[i] = step.value
            else:
                self.assertEqual(values[i], step.value)
                values[i] = 0
        self.assertEqual(tuple(values), result.board.values)

    def test_immediate_contradiction(self):
        board = Board([[0,1,2,3],[4,0,0,0],[0]*4,[0]*4])
        for solve in SOLVERS:
            self.assertEqual(solve(board).status, 'unsolvable')

    def test_rules(self):
        unit = ((0,1,2,3),)
        rule = _deduction({0:{1,2},1:{2,3},2:{2,3},3:{2,3,4}}, unit, [0]*4, 4)
        self.assertEqual(rule[:2], ('Hidden single', [(0,1)]))
        domains = {0:{1,2},1:{1,2},2:{1,2,3,4},3:{3,4}}
        rule = _deduction(domains, unit, [0]*4, 4)
        self.assertTrue(rule[0].startswith('Naked pair'))
        self.assertEqual(rule[2], [(2,1),(2,2)])
        self.assertIsNone(_deduction({i:{1,2} for i in range(3)}, ((0,1,2),), [0]*3, 2))


if __name__ == '__main__':
    unittest.main()
