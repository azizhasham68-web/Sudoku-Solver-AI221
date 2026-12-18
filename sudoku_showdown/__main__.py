import argparse
import json
from . import Board, solve_backtracking, solve_csp, solve_logic

EXAMPLE = [
    [5,3,0,0,7,0,0,0,0], [6,0,0,1,9,5,0,0,0], [0,9,8,0,0,0,0,6,0],
    [8,0,0,0,6,0,0,0,3], [4,0,0,8,0,3,0,0,1], [7,0,0,0,2,0,0,0,6],
    [0,6,0,0,0,0,2,8,0], [0,0,0,4,1,9,0,0,5], [0,0,0,0,8,0,0,7,9],
]


def main():
    parser = argparse.ArgumentParser(description='Compare Sudoku search and inference.')
    parser.add_argument('--solver', choices=['all', 'backtracking', 'csp', 'logic'], default='all')
    parser.add_argument('--puzzle', help='JSON file containing a square matrix; 0 means blank')
    args = parser.parse_args()
    try:
        if args.puzzle:
            with open(args.puzzle, encoding='utf-8') as stream:
                grid = json.load(stream)
        else:
            grid = EXAMPLE
        board = Board(grid)
    except (OSError, ValueError, TypeError) as error:
        parser.error(str(error))
    solvers = {'backtracking': solve_backtracking, 'csp': solve_csp, 'logic': solve_logic}
    for name, solve in solvers.items():
        if args.solver not in ('all', name):
            continue
        result = solve(board, trace=False)
        print(f'\n{name}: {result.status}\n{result.board}')
        print(result.metrics)


if __name__ == '__main__':
    main()
