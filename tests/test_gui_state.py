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
        app.viewing_final = True
        app.final_requested = False
        app.replay_values = {}
        app.speed = Mock()
        app.speed.get.return_value = 12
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
        self.assertEqual(app.replay_button.configure.call_args.kwargs['state'], 'disabled')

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
        self.assertTrue(app.playing)
        self.assertEqual(app.positions['search'], 1)
        first = result.steps[0]
        app.panels['search']['view'].show.assert_called_with(
            app.input_board, app.replay_values['search'], first.row * app.input_board.size + first.column)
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

    def test_comparison_starts_animation_without_showing_final_board(self):
        app = self.app()
        results = app.results.copy()
        app.results.clear()
        app.viewing_final = False
        for key, result in results.items():
            process, output = Mock(), Mock()
            process.is_alive.return_value = False
            output.get_nowait.return_value = ('ok', result)
            app.jobs[key] = (process, output, 0)
        app.poll()
        self.assertTrue(app.playing)
        self.assertFalse(app.viewing_final)
        self.assertEqual(app.positions, {'search': 1, 'logic': 1})
        for key, result in results.items():
            self.assertNotEqual(tuple(app.replay_values[key]), result.board.values)
            self.assertFalse(any(call.args[1] == result.board.values
                                 for call in app.panels[key]['view'].show.call_args_list
                                 if len(call.args) > 1))
        app.replay_button.configure.assert_called_with(text='Pause', state='normal')
        app.stop_button.configure.assert_called_with(state='normal')

    def test_pause_resume_stop_and_final_results(self):
        app = self.app()
        app.toggle_play()
        position = app.positions.copy()
        app.toggle_play()
        self.assertFalse(app.playing)
        self.assertEqual(app.positions, position)
        app.replay_button.configure.assert_called_with(text='Resume', state='normal')
        app.toggle_play()
        self.assertTrue(app.playing)
        self.assertGreater(app.positions['search'], position['search'])
        position = app.positions.copy()
        app.stop()
        self.assertFalse(app.playing)
        self.assertIsNone(app.timer)
        self.assertEqual(app.positions, position)
        app.tick()  # Even a stale callback must not advance a stopped animation.
        self.assertEqual(app.positions, position)
        app.show_results()
        self.assertTrue(app.viewing_final)
        for key, result in app.results.items():
            app.panels[key]['view'].show.assert_called_with(app.input_board, result.board.values)
        app.final_button.configure.assert_called_with(state='disabled')
        app.replay_button.configure.assert_called_with(text='Replay', state='normal')
        app.toggle_play()
        self.assertEqual(app.positions, {'search': 1, 'logic': 1})

    def test_show_final_results_cancels_scheduled_animation(self):
        app = self.app()
        app.toggle_play()
        timer = app.timer
        app.show_results()
        app.root.after_cancel.assert_called_with(timer)
        self.assertFalse(app.playing)
        self.assertTrue(app.viewing_final)
        position = app.positions.copy()
        app.tick()
        self.assertEqual(app.positions, position)

    def test_show_results_during_calculation_skips_animation(self):
        app = self.app()
        result = app.results.pop('search')
        process, output = Mock(), Mock()
        process.is_alive.return_value = False
        output.get_nowait.return_value = ('ok', result)
        app.jobs = {'search': (process, output, 0)}
        app.show_results()
        self.assertTrue(app.final_requested)
        app.stop_button.configure.assert_called_with(state='normal')
        app.poll()
        self.assertFalse(app.playing)
        self.assertTrue(app.viewing_final)
        self.assertEqual(app.positions['search'], len(result.steps))
        app.panels['search']['view'].show.assert_called_with(app.input_board, result.board.values)
        app.root.after.assert_not_called()

    def test_waiting_for_other_solver_does_not_reveal_solution(self):
        app = self.app()
        result = app.results['logic']
        app.results.clear()
        process, output, waiting, waiting_output = Mock(), Mock(), Mock(), Mock()
        process.is_alive.return_value = False
        output.get_nowait.return_value = ('ok', result)
        waiting.is_alive.return_value = True
        waiting_output.get_nowait.side_effect = queue.Empty
        app.jobs = {'logic': (process, output, 0), 'search': (waiting, waiting_output, 0)}
        with patch('sudoku_showdown.gui.time.monotonic', return_value=1):
            app.poll()
        app.panels['logic']['view'].show.assert_not_called()
        self.assertFalse(app.playing)
        app.stop()
        self.assertIn('logic', app.results)
        self.assertEqual(app.positions['logic'], 0)
        app.toggle_play()
        self.assertTrue(app.playing)

    def test_no_step_results_show_outcome_without_animation(self):
        for board in (Board([[1]]), Board([[0,1,2,3],[4,0,0,0],[0]*4,[0]*4])):
            with self.subTest(board=board):
                app = self.app()
                app.input_board = board
                app.results.clear()
                result = solve_csp(board)
                process, output = Mock(), Mock()
                process.is_alive.return_value = False
                output.get_nowait.return_value = ('ok', result)
                app.jobs = {'search': (process, output, 0)}
                app.poll()
                self.assertFalse(app.playing)
                self.assertTrue(app.viewing_final)
                app.panels['search']['view'].show.assert_called_with(board, result.board.values)
                self.assertEqual(app.replay_button.configure.call_args.kwargs['state'], 'disabled')

    def test_natural_completion_and_truncated_animation(self):
        for limit, truncated in ((None, False), (2, True)):
            with self.subTest(limit=limit):
                app = self.app()
                app.results = {'search': solve_csp(app.input_board, trace_limit=limit)}
                app.positions = {'search': len(app.results['search'].steps)}
                app.toggle_play()
                while app.playing:
                    app.tick()
                self.assertTrue(app.exhausted())
                self.assertEqual(app.viewing_final, not truncated)
                app.stop_button.configure.assert_called_with(state='disabled')
                if truncated:
                    app.final_button.configure.assert_called_with(state='normal')
                app.show_results()
                app.panels['search']['view'].show.assert_called_with(app.input_board, app.results['search'].board.values)

    def test_compare_resets_previous_animation_and_allows_skip(self):
        app = self.app()
        app.toggle_play()
        timer = app.timer
        app.read_board = Mock(return_value=app.input_board)
        app.method = Mock()
        app.method.get.return_value = 'CSP search'
        app.context = Mock()
        app.compare()
        app.root.after_cancel.assert_called_with(timer)
        self.assertFalse(app.playing)
        self.assertFalse(app.results)
        self.assertFalse(app.viewing_final)
        self.assertFalse(app.final_requested)
        self.assertEqual(set(app.jobs), {'search', 'logic'})
        app.final_button.configure.assert_called_with(state='normal')
        app.stop_button.configure.assert_called_with(state='normal')
        self.assertEqual(app.replay_button.configure.call_args.kwargs['state'], 'disabled')

    def test_invalid_input_starts_no_workers(self):
        app = self.app()
        app.read_board = Mock(side_effect=ValueError('Duplicate givens'))
        app.context = Mock()
        app.compare()
        app.context.Process.assert_not_called()
        self.assertFalse(app.results)
        self.assertFalse(app.jobs)
        app.final_button.configure.assert_called_with(state='disabled')
        app.message.set.assert_called_with('Check your puzzle: Duplicate givens')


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
