from . import Board, solve_backtracking, solve_csp, solve_logic

EXAMPLE = [
    [5,3,0,0,7,0,0,0,0], [6,0,0,1,9,5,0,0,0], [0,9,8,0,0,0,0,6,0],
    [8,0,0,0,6,0,0,0,3], [4,0,0,8,0,3,0,0,1], [7,0,0,0,2,0,0,0,6],
    [0,6,0,0,0,0,2,8,0], [0,0,0,4,1,9,0,0,5], [0,0,0,0,8,0,0,7,9],
]


def main():
    board = Board(EXAMPLE)
    print(board)
    for solve in (solve_backtracking, solve_csp, solve_logic,):
        result = solve(board, trace=False)
        print(result.solver, result.status)
        print(result.board)
        print(result.metrics)


if __name__ == '__main__':
    main()
