"""Tkinter comparison app. Solver processes keep the window responsive."""
import multiprocessing as mp
import queue
import time
import tkinter as tk
from math import isqrt
from tkinter import ttk

from . import Board, solve_backtracking, solve_csp, solve_logic
from .__main__ import EXAMPLE

BG = '#f2f5fa'
INK = '#17263e'
MUTED = '#596a80'
BLUE = '#285ddb'
TEAL = '#087c76'
PRESETS = {
    'Easy · 9×9': EXAMPLE,
    'Challenge · 9×9': [[int(c) for c in row] for row in (
        '100007090', '030020008', '009600500', '005300900', '010080002',
        '600004000', '300000010', '040000007', '007000300')],
    'Mini · 4×4': [[1,0,0,4],[0,4,1,0],[0,1,4,0],[4,0,0,1]],
    'Large demo · 16×16': [[0 if (r+c) % 5 == 0 else (r*4+r//4+c) % 16+1
                            for c in range(16)] for r in range(16)],
}
SOLVERS = {'CSP search': solve_csp, 'Plain backtracking': solve_backtracking,
           'Logic agent': solve_logic}


def solve_worker(output, name, grid):
    """Only plain data crosses processes; no Tk objects are used in workers."""
    try:
        result = SOLVERS[name](Board(grid), trace=True, trace_limit=20000)
        output.put(('ok', result))
    except Exception as error:
        output.put(('error', str(error)))


class GridView(tk.Canvas):
    def __init__(self, parent, accent=BLUE):
        super().__init__(parent, background='white', highlightthickness=0,
                         width=324, height=324)
        self.accent = accent
        self.board = Board([[0]*9 for _ in range(9)])
        self.values = list(self.board.values)
        self.active = None
        self._layout = None
        self._painted = []
        self._items = []
        self.bind('<Configure>', lambda event: self.draw())

    def show(self, board, values=None, active=None):
        self.board = board
        self.values = list(board.values if values is None else values)
        self.active = active
        self.draw()

    def draw(self):
        # Keep canvas objects alive. Remote desktops otherwise have to transmit
        # an entire erased/repainted board for every replay event.
        n, box = self.board.size, isqrt(self.board.size)
        side = min(max(self.winfo_width(), 10), max(self.winfo_height(), 10))-4
        cell, offset = side/n, 2
        givens = self.board.values
        layout = (n, side, givens)
        if layout != self._layout:
            self.delete('all')
            self._items = []
            self._painted = [None] * (n*n)
            for i in range(n*n):
                r, c = divmod(i, n)
                x, y = offset+c*cell, offset+r*cell
                rectangle = self.create_rectangle(x, y, x+cell, y+cell, fill='white', outline='')
                text = self.create_text(x+cell/2, y+cell/2, text='',
                    fill=INK if givens[i] else self.accent,
                    font=('DejaVu Sans', max(9, int(cell*.43)),
                          'bold' if givens[i] else 'normal'))
                self._items.append((rectangle, text))
            for k in range(n+1):
                color, width = (INK, 2) if k % box == 0 else ('#dbe2ed', 1)
                self.create_line(offset+k*cell, offset, offset+k*cell, offset+side, fill=color, width=width)
                self.create_line(offset, offset+k*cell, offset+side, offset+k*cell, fill=color, width=width)
            self._layout = layout
        for i, value in enumerate(self.values):
            fill = '#dbebff' if i == self.active else '#f1f4f8' if givens[i] else 'white'
            state = (value, fill)
            previous = self._painted[i]
            if state == previous:
                continue
            rectangle, text = self._items[i]
            if previous is None or previous[1] != fill:
                self.itemconfigure(rectangle, fill=fill)
            if previous is None or previous[0] != value:
                self.itemconfigure(text, text=str(value) if value else '')
            self._painted[i] = state


class SudokuApp:
    def __init__(self, root):
        self.root = root
        root.title('Sudoku Showdown')
        root.geometry('1180x790')
        root.minsize(1080, 740)
        root.configure(bg=BG)
        self.jobs = {}
        self.results = {}
        self.positions = {}
        self.replay_values = {}
        self.playing = False
        self.viewing_final = False
        self.final_requested = False
        self.timer = None
        self.poll_timer = None
        self.context = mp.get_context('spawn')
        self.input_board = Board(EXAMPLE)
        self.build()
        self.load_preset()
        root.protocol('WM_DELETE_WINDOW', self.close)

    def build(self):
        style = ttk.Style()
        style.theme_use('clam')
        style.configure('TFrame', background=BG)
        style.configure('TLabel', background=BG, foreground=INK, font=('DejaVu Sans', 10))
        style.configure('TButton', font=('DejaVu Sans', 10), padding=(12, 8))
        style.configure('Primary.TButton', foreground='white', background=BLUE)
        style.map('Primary.TButton', background=[('active', '#1747b0')])
        style.configure('TCombobox', padding=6)
        top = ttk.Frame(self.root, padding=(24, 18))
        top.pack(fill='x')
        ttk.Label(top, text='SUDOKU SHOWDOWN', font=('DejaVu Sans', 24, 'bold')).pack(anchor='w')
        ttk.Label(top, text='Search meets deduction. Watch two AI approaches solve the same puzzle.',
                  foreground=MUTED).pack(anchor='w', pady=(6,0))
        toolbar = ttk.Frame(self.root, padding=(24,0,24,14))
        toolbar.pack(fill='x')
        self.preset = tk.StringVar(value='Easy · 9×9')
        self.preset_box = ttk.Combobox(toolbar, textvariable=self.preset, values=list(PRESETS),
                                       state='readonly', width=23)
        self.preset_box.pack(side='left')
        self.preset_box.bind('<<ComboboxSelected>>', lambda e: self.load_preset())
        ttk.Button(toolbar, text='Load preset', command=self.load_preset).pack(side='left', padx=7)
        ttk.Button(toolbar, text='Clear grid', command=self.clear).pack(side='left')
        ttk.Label(toolbar, text='Search method:').pack(side='left', padx=(22,8))
        self.method = tk.StringVar(value='CSP search')
        self.method_box = ttk.Combobox(toolbar, textvariable=self.method,
                         values=['CSP search', 'Plain backtracking'], state='readonly', width=20)
        self.method_box.pack(side='left')
        self.method_box.bind('<<ComboboxSelected>>', lambda e: self.invalidate())
        self.compare_button = ttk.Button(toolbar, text='Compare solvers', style='Primary.TButton', command=self.compare)
        self.compare_button.pack(side='right')
        body = ttk.Frame(self.root, padding=(24,0,24,0))
        body.pack(fill='both', expand=True)
        for i in range(3):
            body.columnconfigure(i, weight=1, uniform='cards')
        body.rowconfigure(0, weight=1)
        left = tk.Frame(body, bg='white', padx=14, pady=14)
        left.grid(row=0, column=0, sticky='nsew', padx=(0,10))
        tk.Label(left, text='01  YOUR PUZZLE', bg='white', fg=INK,
                 font=('DejaVu Sans', 12, 'bold')).pack(anchor='w')
        tk.Label(left, text='Click a cell to edit. Leave blanks empty.', bg='white', fg=MUTED,
                 font=('DejaVu Sans', 9)).pack(anchor='w', pady=(6,12))
        self.editor = tk.Frame(left, bg=INK)
        self.editor.pack(anchor='n')
        self.entry_hint = tk.Label(left, text='', bg='white', fg=MUTED,
                                   justify='left', wraplength=290, font=('DejaVu Sans',9))
        self.entry_hint.pack(anchor='w', pady=14)
        self.reset_button = ttk.Button(left, text='Reset to loaded puzzle', command=self.load_preset)
        self.reset_button.pack(anchor='w')
        self.panels = {}
        for column, key, title, accent in [(1,'search','02  CSP SEARCH',BLUE),(2,'logic','03  LOGIC AGENT',TEAL)]:
            card = tk.Frame(body, bg='white', padx=14, pady=14)
            card.grid(row=0, column=column, sticky='nsew', padx=(0,10) if column==1 else 0)
            title_label = tk.Label(card, text=title, bg='white', fg=accent, font=('DejaVu Sans',12,'bold'))
            title_label.pack(anchor='w')
            status = tk.StringVar(value='Ready')
            tk.Label(card, textvariable=status, bg='white', fg=MUTED,
                     font=('DejaVu Sans',9)).pack(anchor='w', pady=(6,12))
            view = GridView(card, accent)
            view.pack(fill='x')
            metrics = tk.StringVar(value='')
            tk.Label(card, textvariable=metrics, bg='white', fg=INK, justify='left',
                     font=('DejaVu Sans',10), anchor='w').pack(fill='x', pady=(14,8))
            explanation = tk.StringVar(value='Compare solvers to see the result.')
            tk.Label(card, textvariable=explanation, bg='white', fg=MUTED, justify='left',
                     wraplength=290, font=('DejaVu Sans',9), anchor='nw').pack(fill='x')
            self.panels[key] = dict(view=view, title=title_label, status=status,
                                    metrics=metrics, explanation=explanation)
        bottom = ttk.Frame(self.root, padding=(24,12,24,8))
        bottom.pack(fill='x')
        self.replay_button = ttk.Button(bottom, text='Replay', command=self.toggle_play)
        self.replay_button.pack(side='left')
        self.step_button = ttk.Button(bottom, text='One step', command=self.step_once)
        self.step_button.pack(side='left', padx=7)
        self.final_button = ttk.Button(bottom, text='Show final results', command=self.show_results)
        self.final_button.pack(side='left')
        ttk.Label(bottom, text='Replay speed').pack(side='left', padx=(20,6))
        self.speed = tk.DoubleVar(value=12)
        ttk.Scale(bottom, from_=1, to=60, variable=self.speed, length=120).pack(side='left')
        self.stop_button = ttk.Button(bottom, text='Stop', command=self.stop)
        self.stop_button.pack(side='right')
        self.message = tk.StringVar(value='')
        ttk.Label(self.root, textvariable=self.message, foreground=MUTED,
                  padding=(24,0,24,14), wraplength=1100).pack(fill='x')
        self.update_controls()

    def update_controls(self):
        busy = bool(self.jobs)
        can_replay = not busy and any(result.steps for result in self.results.values())
        label = 'Pause' if self.playing else (
            'Resume' if can_replay and not self.viewing_final and not self.exhausted()
            else 'Replay')
        self.replay_button.configure(text=label, state='normal' if can_replay else 'disabled')
        self.step_button.configure(state='normal' if can_replay else 'disabled')
        can_show = (busy and not self.final_requested) or (bool(self.results) and not self.viewing_final)
        self.final_button.configure(state='normal' if can_show else 'disabled')
        self.stop_button.configure(state='normal' if busy or self.playing else 'disabled')
        self.compare_button.configure(state='disabled' if busy else 'normal')

    def pause(self):
        self.playing = False
        if self.timer:
            self.root.after_cancel(self.timer)
            self.timer = None
        self.update_controls()

    def stop(self):
        had_jobs = bool(self.jobs)
        self.pause()
        if self.poll_timer:
            self.root.after_cancel(self.poll_timer)
            self.poll_timer = None
        for key, (process, output, started) in list(self.jobs.items()):
            self.dispose(process, output)
            self.panels[key]['status'].set('Stopped — no conclusion')
        self.jobs.clear()
        self.final_requested = False
        if had_jobs:
            self.restart_replay()
            self.message.set('Calculation stopped. Completed results are kept; Resume animates them, or choose Show final results.' if self.results
                             else 'Calculation stopped. No completed results are available. Click Compare solvers to try again.')
        elif self.results and not self.exhausted() and not self.viewing_final:
            self.message.set('Animation stopped. Resume continues from this step; Show final results skips to the outcome.')
        else:
            self.message.set('Stopped. Edit the puzzle or compare again.')
        self.update_controls()

    @staticmethod
    def dispose(process, output):
        if process.is_alive():
            process.terminate()
        process.join(timeout=.2)
        output.close()

    def invalidate(self, *args):
        self.stop()
        self.results.clear()
        self.positions.clear()
        self.replay_values.clear()
        self.viewing_final = self.final_requested = False
        self.update_controls()
        for key, panel in self.panels.items():
            panel['status'].set('Ready')
            panel['metrics'].set('')
            panel['explanation'].set('Compare solvers to see the result.')
            panel['view'].show(Board([[0]*self.n for _ in range(self.n)]))
        self.panels['search']['title'].configure(text='02  '+self.method.get().upper())
        self.message.set('Ready. Edit the puzzle, then click Compare solvers.')

    def set_grid(self, grid):
        self.n = len(grid)
        self.invalidate()
        for widget in self.editor.winfo_children():
            widget.destroy()
        self.variables = []
        box = isqrt(self.n)
        cell = 288//self.n
        for r in range(self.n):
            row = []
            for c in range(self.n):
                holder = tk.Frame(self.editor, width=cell, height=cell, bg='white')
                holder.grid(row=r, column=c, padx=(2 if c % box==0 else 0,1),
                            pady=(2 if r % box==0 else 0,1))
                holder.grid_propagate(False)
                variable = tk.StringVar(value=str(grid[r][c]) if grid[r][c] else '')
                entry = tk.Entry(holder, textvariable=variable, justify='center', relief='flat',
                                 bg='white', fg=INK, insertbackground=BLUE,
                                 font=('DejaVu Sans', max(9,int(cell*.46))))
                entry.place(relwidth=1, relheight=1)
                entry.bind('<FocusIn>', lambda event: event.widget.select_range(0, 'end'))
                variable.trace_add('write', self.invalidate)
                row.append(variable)
            self.variables.append(row)
        self.entry_hint.configure(text=f'{self.n} × {self.n} grid · digits 1–{self.n}\n'
                                  'Gray cells in the results are your original clues.')
        board = Board(grid)
        for panel in self.panels.values():
            panel['view'].show(board)

    def load_preset(self):
        self.set_grid(PRESETS[self.preset.get()])

    def clear(self):
        self.set_grid([[0]*self.n for _ in range(self.n)])

    def read_board(self):
        grid = []
        for r, row in enumerate(self.variables):
            parsed = []
            for c, variable in enumerate(row):
                text = variable.get().strip()
                if text and not text.isdecimal():
                    raise ValueError(f'Row {r+1}, column {c+1}: enter a whole number or leave it blank.')
                parsed.append(int(text) if text else 0)
            grid.append(parsed)
        return Board(grid)

    def compare(self):
        self.stop()
        self.results.clear()
        self.positions.clear()
        self.replay_values.clear()
        self.viewing_final = self.final_requested = False
        self.update_controls()
        try:
            self.input_board = self.read_board()
        except ValueError as error:
            self.message.set(f'Check your puzzle: {error}')
            return
        for key, name in [('search', self.method.get()), ('logic', 'Logic agent')]:
            panel = self.panels[key]
            panel['view'].show(self.input_board)
            panel['metrics'].set('')
            panel['status'].set('Solving…')
            panel['explanation'].set('')
            output = self.context.Queue()
            process = self.context.Process(target=solve_worker, args=(output, name, self.input_board.grid), daemon=True)
            process.start()
            self.jobs[key] = (process, output, time.monotonic())
        self.update_controls()
        self.message.set('Calculating; animation starts automatically afterward. Show final results skips animation when ready. Stop cancels calculation.')
        self.poll_timer = self.root.after(50, self.poll)

    def poll(self):
        self.poll_timer = None
        if not self.jobs:
            return
        for key, (process, output, started) in list(self.jobs.items()):
            try:
                kind, value = output.get_nowait()
            except queue.Empty:
                alive = process.is_alive()
                if alive and time.monotonic()-started < 15:
                    continue
                # The worker may have queued its result and exited between our
                # first queue read and the liveness check. Read once more before
                # discarding the job; keep both reads nonblocking for Tk.
                try:
                    kind, value = output.get_nowait()
                except queue.Empty:
                    self.panels[key]['status'].set('Time limit — no conclusion' if alive else 'Worker exited — no conclusion')
                    self.dispose(process, output)
                    del self.jobs[key]
                    continue
            if kind == 'ok':
                self.results[key] = value
                if self.final_requested:
                    self.render_result(key)
                else:
                    self.panels[key]['status'].set('Ready to animate')
                    self.panels[key]['explanation'].set('Waiting for the other solver before animation.')
            else:
                self.panels[key]['status'].set('Error')
                self.panels[key]['explanation'].set(value)
            self.dispose(process, output)
            del self.jobs[key]
        if self.jobs:
            self.poll_timer = self.root.after(50, self.poll)
            self.update_controls()
        elif self.results:
            if self.final_requested:
                self.show_results()
            else:
                self.restart_replay()
                if self.exhausted():
                    self.show_results()
                else:
                    self.toggle_play()
        else:
            self.update_controls()
            self.message.set('No results are available. Check each solver status, then edit the puzzle or compare again.')

    def render_result(self, key):
        result, panel = self.results[key], self.panels[key]
        panel['view'].show(self.input_board, result.board.values)
        panel['status'].set({'solved':'Solved', 'stuck':'Stuck — more rules or search needed',
                             'unsolvable':'No solution'}[result.status])
        self.render_metrics(key)
        note = {
            'solved': 'Final solution. Replay shows the recorded solving steps.',
            'stuck': 'Final partial board. These logic rules cannot make further progress.',
            'unsolvable': 'The entered clues cannot all be satisfied. Edit the clues or reset the puzzle.',
        }[result.status]
        if not result.steps:
            note += ' No solving steps were needed or recorded.'
        elif result.trace_truncated:
            note += ' Replay contains only the first 20,000 events.'
        panel['explanation'].set(note)

    def render_metrics(self, key):
        result, panel = self.results[key], self.panels[key]
        m = result.metrics
        detail = f'{m.nodes:,} assignments · {m.backtracks:,} backtracks' if key=='search' else f'{m.rule_applications:,} rule applications · {m.eliminations:,} removals'
        panel['metrics'].set(f'{m.elapsed_seconds*1000:.2f} ms\n{detail}')

    def restart_replay(self):
        self.viewing_final = False
        self.positions = {key:0 for key in self.results}
        self.replay_values = {key:list(self.input_board.values) for key in self.results}
        for key in self.results:
            result, panel = self.results[key], self.panels[key]
            self.render_metrics(key)
            if result.steps:
                panel['view'].show(self.input_board)
                panel['status'].set(f'Animation · 0 / {len(result.steps):,}')
                panel['explanation'].set('Recorded solving steps. Show final results skips the animation.')
            else:
                self.render_result(key)

    def exhausted(self):
        return all(self.positions.get(key,0) >= len(result.steps) for key,result in self.results.items())

    def advance(self):
        for key, result in self.results.items():
            pos = self.positions[key]
            if pos >= len(result.steps):
                continue
            step = result.steps[pos]
            i = step.row*self.input_board.size+step.column
            if step.kind == 'assign':
                self.replay_values[key][i] = step.value
            elif step.kind == 'unassign':
                self.replay_values[key][i] = 0
            self.positions[key] += 1
            panel = self.panels[key]
            panel['view'].show(self.input_board, self.replay_values[key], i)
            panel['status'].set(f'Animation · {pos+1:,} / {len(result.steps):,}')
            verb = {'assign':'Place', 'unassign':'Undo', 'eliminate':'Remove candidate'}[step.kind]
            panel['explanation'].set(f'{verb} {step.value} at row {step.row+1}, column {step.column+1}. {step.reason}')
            if self.positions[key] == len(result.steps):
                if result.trace_truncated:
                    panel['status'].set('Animation limit reached')
                    panel['explanation'].set('The recording is incomplete. Show final results displays the actual outcome.')
                else:
                    self.render_result(key)

    def finish_replay(self):
        self.pause()
        if any(result.trace_truncated for result in self.results.values()):
            self.message.set('Animation limit reached. Click Show final results to see the actual outcome.')
        else:
            self.show_results()

    def step_once(self):
        if self.jobs:
            return
        self.pause()
        if not any(result.steps for result in self.results.values()):
            return
        if self.viewing_final or self.exhausted():
            self.restart_replay()
        self.advance()
        if self.exhausted():
            self.finish_replay()
        else:
            self.update_controls()
            self.message.set('Animation paused after one step. Resume continues; Show final results skips to the outcome.')

    def toggle_play(self):
        if self.jobs:
            return
        if self.playing:
            self.pause()
            self.message.set('Animation paused. Resume continues; Show final results skips to the outcome.')
        elif any(result.steps for result in self.results.values()):
            if self.viewing_final or self.exhausted():
                self.restart_replay()
            self.playing = True
            self.update_controls()
            self.message.set('Animating recorded steps. Pause or Stop freezes the animation; Show final results skips to the outcome. Timings exclude animation.')
            self.tick()

    def tick(self):
        self.timer = None
        if not self.playing:
            return
        self.advance()
        if self.exhausted():
            self.finish_replay()
        else:
            self.timer = self.root.after(max(16, int(1000/self.speed.get())), self.tick)

    def show_results(self):
        self.pause()
        if not self.results and not self.jobs:
            self.message.set('Click Compare solvers first to calculate results.')
            return
        self.final_requested = bool(self.jobs)
        self.viewing_final = True
        for key in self.results:
            self.render_result(key)
        self.positions = {key:len(result.steps) for key,result in self.results.items()}
        self.update_controls()
        self.message.set('Waiting for remaining calculations; final results will appear without animation.' if self.jobs
                         else 'Final results shown. Replay starts the animation again; Compare solvers runs a new comparison.')

    def close(self):
        self.stop()
        self.root.destroy()


def main():
    mp.freeze_support()
    root = tk.Tk()
    SudokuApp(root)
    root.mainloop()


if __name__ == '__main__':
    main()
