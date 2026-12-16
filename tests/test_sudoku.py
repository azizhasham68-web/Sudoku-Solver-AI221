import unittest
from sudoku_showdown import Board, solve_backtracking, solve_csp
from sudoku_showdown.__main__ import EXAMPLE

SOLVERS = (solve_backtracking, solve_csp,)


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

    def test_immediate_contradiction(self):
        board = Board([[0,1,2,3],[4,0,0,0],[0]*4,[0]*4])
        for solve in SOLVERS:
            self.assertEqual(solve(board).status, 'unsolvable')


if __name__ == '__main__':
    unittest.main()
