"""Controller tests use mock widgets; no display server is needed."""
import queue
import unittest
from unittest.mock import Mock, patch
from sudoku_showdown import Board, solve_csp, solve_logic
from sudoku_showdown.gui import SudokuApp, PRESETS


class GuiStateTests(unittest.TestCase):
    def app(self):
        app = SudokuApp.__new__(SudokuApp)
        app.root = Mock()
        app.timer = app.poll_timer = None
        app.playing = False
        app.jobs = {}
        app.input_board = Board(PRESETS['Easy · 9×9'])
        app.results = {'search':solve_csp(app.input_board), 'logic':solve_logic(app.input_board)}
        app.positions = {k:len(v.steps) for k,v in app.results.items()}
        app.panels = {k:{name:Mock() for name in ('view','status','metrics','explanation')} for k in app.results}
        for name in ('compare_button','stop_button','replay_button','step_button','final_button','message'):
            setattr(app, name, Mock())
        return app

    def test_replay_reaches_both_final_boards(self):
        app = self.app()
        app.step_once()
        self.assertEqual(app.positions, {'search':1,'logic':1})
        while not app.exhausted():
            app.advance()
        for key, result in app.results.items():
            self.assertEqual(tuple(app.replay_values[key]), result.board.values)

    def test_stop_preserves_completed_result_and_allows_replay(self):
        app = self.app()
        del app.results['search']
        app.positions = {}
        process, output = Mock(), Mock()
        app.jobs = {'search':(process,output,0)}
        app.stop()
        process.terminate.assert_called_once()
        output.close.assert_called_once()
        self.assertFalse(app.jobs)
        app.step_once()
        self.assertEqual(app.positions['logic'],1)

    def test_edit_invalidates_results_and_cancels_animation(self):
        app = self.app()
        app.n = 9
        app.method = Mock()
        app.method.get.return_value = 'CSP search'
        for panel in app.panels.values():
            panel['title'] = Mock()
        app.timer = 'timer-id'
        app.invalidate()
        self.assertEqual(app.results,{})
        app.root.after_cancel.assert_called_once_with('timer-id')
        app.replay_button.configure.assert_called_with(state='disabled')

    def test_all_presets_validate(self):
        for name, grid in PRESETS.items():
            with self.subTest(preset=name):
                result = solve_csp(Board(grid),trace=False)
                self.assertTrue(result.board.solved)

    def test_poll_keeps_result_queued_just_before_worker_exit(self):
        app = self.app()
        result = app.results.pop('search')
        process, output = Mock(), Mock()
        process.is_alive.return_value = False
        output.get_nowait.side_effect = [queue.Empty, ('ok', result)]
        app.jobs = {'search': (process, output, 0)}
        app.poll()
        self.assertIs(app.results['search'], result)
        app.panels['search']['status'].set.assert_called_with('Solved')
        self.assertEqual(app.positions['search'], len(result.steps))
        self.assertFalse(app.jobs)
        output.close.assert_called_once()
        process.terminate.assert_not_called()

    def test_poll_keeps_error_queued_just_before_worker_exit(self):
        app = self.app()
        del app.results['search']
        process, output = Mock(), Mock()
        process.is_alive.return_value = False
        output.get_nowait.side_effect = [queue.Empty, ('error', 'Solver failed')]
        app.jobs = {'search': (process, output, 0)}
        app.poll()
        app.panels['search']['status'].set.assert_called_with('Error')
        app.panels['search']['explanation'].set.assert_called_with('Solver failed')
        self.assertNotIn('search', app.results)
        self.assertFalse(app.jobs)

    def test_poll_handles_empty_queue_for_running_exited_and_timed_out_workers(self):
        for alive, elapsed, status in (
            (True, 1, None),
            (False, 1, 'Worker exited — no conclusion'),
            (True, 16, 'Time limit — no conclusion'),
        ):
            with self.subTest(alive=alive, elapsed=elapsed):
                app = self.app()
                del app.results['search']
                process, output = Mock(), Mock()
                process.is_alive.return_value = alive
                output.get_nowait.side_effect = queue.Empty
                app.jobs = {'search': (process, output, 0)}
                with patch('sudoku_showdown.gui.time.monotonic', return_value=elapsed):
                    app.poll()
                self.assertNotIn('search', app.results)
                if status is None:
                    self.assertIn('search', app.jobs)
                    output.close.assert_not_called()
                    app.root.after.assert_called_once_with(50, app.poll)
                else:
                    app.panels['search']['status'].set.assert_called_with(status)
                    self.assertFalse(app.jobs)
                    output.close.assert_called_once()
                    if alive:
                        process.terminate.assert_called_once()


class GridRenderingTests(unittest.TestCase):
    def test_replay_updates_only_changed_cells(self):
        from sudoku_showdown.gui import GridView
        canvas = Mock()
        canvas.board = Board(PRESETS['Easy · 9×9'])
        canvas.values = list(canvas.board.values)
        canvas.active = None
        canvas._layout = None
        canvas._painted = []
        canvas._items = []
        canvas.winfo_width.return_value = 324
        canvas.winfo_height.return_value = 324
        GridView.draw(canvas)
        canvas.reset_mock()
        GridView.draw(canvas)
        canvas.itemconfigure.assert_not_called()
        canvas.delete.assert_not_called()
        canvas.values[2] = 4
        canvas.active = 2
        GridView.draw(canvas)
        self.assertEqual(canvas.itemconfigure.call_count, 2)
        canvas.delete.assert_not_called()
        canvas.create_text.assert_not_called()
        canvas.reset_mock()
        canvas.active = 3
        GridView.draw(canvas)
        self.assertEqual(canvas.itemconfigure.call_count, 2)
        canvas.delete.assert_not_called()
        canvas.winfo_width.return_value = 280
        GridView.draw(canvas)
        canvas.delete.assert_called_once_with('all')


if __name__ == '__main__':
    unittest.main()
