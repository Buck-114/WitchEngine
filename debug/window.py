"""评测机 + agent 的 tkinter 调试窗口。

左边 Player，右边 Witch；每边上半显示 agent 内的 val / par，下半显示
该侧可见的输入输出。开始前可以选择两侧各自使用贪心还是手操，并调整 n。

运行：``python -m debug.window``
"""
import json
import random
import sys
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from debug.session import DebugSession, parse_seeds  # noqa: E402
from debug.io_session import FACTORIES, PureIODebugSession  # noqa: E402
from modes.classic.agent.greedy.player import player_tiers  # noqa: E402
from modes.classic.agent.greedy.witch import (  # noqa: E402
    WITCH_DIFFICULTIES,
    WITCH_DIFFICULTY_BY_NAME,
)

MONO = ("Consolas", 10)
AUTO_MS = 600


# 作用：调试窗口。
# 输入：root（root）。
# 输出：DebugWindow实例。
class DebugWindow:
    """把 DebugSession 的状态画成左右两栏，并提供单步 / 自动控制。"""

    # 作用：执行__init__对应的操作。
    # 输入：root（root）。
    # 输出：无（初始化对象状态）。
    def __init__(self, root):
        self.root = root
        self.session = None
        self.session_settings = None
        self.seeds = []
        self.seed_index = 0
        self.random_seeds = set()
        self.auto_after = None
        self.auto_var = tk.BooleanVar(value=False)
        self._last_waiting = None
        self._prefill_key = None
        self._build()
        self._on_reset()

    # ---------- 界面搭建 ----------
    # 作用：搭建整个窗口。
    # 输入：无。
    # 输出：None。
    def _build(self):
        self.root.title("WitchEngine 调试窗口")
        width = min(1500, max(1000, self.root.winfo_screenwidth() - 80))
        height = min(900, max(650, self.root.winfo_screenheight() - 120))
        self.root.geometry(f"{width}x{height}+40+40")
        self.root.minsize(min(1100, width), min(650, height))
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(1, weight=1)

        self._build_settings()
        self.tabs = ttk.Notebook(self.root)
        self.tabs.grid(row=1, column=0, sticky="nsew", padx=6, pady=4)
        self.body = ttk.Frame(self.tabs)
        self.body.columnconfigure(0, weight=1, uniform="side")
        self.body.columnconfigure(1, weight=1, uniform="side")
        self.body.rowconfigure(0, weight=1, uniform="side_rows")
        self.body.rowconfigure(1, weight=1, uniform="side_rows")
        self.tabs.add(self.body, text="经典评测机")
        self._build_player()
        self._build_witch()
        self._build_io_tab()
        self._build_controls()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    # 作用：顶部参数栏。
    # 输入：无。
    # 输出：None。
    def _build_settings(self):
        bar = ttk.Frame(self.root, padding=(6, 5))
        bar.grid(row=0, column=0, sticky="ew")
        bar.columnconfigure(0, weight=1)
        row1 = ttk.Frame(bar)
        row1.grid(row=0, column=0, sticky="ew")
        row2 = ttk.Frame(bar)
        row2.grid(row=1, column=0, sticky="ew", pady=(4, 0))
        row3 = ttk.Frame(bar)
        row3.grid(row=2, column=0, sticky="ew", pady=(4, 0))

        self.mode_var = tk.StringVar(value="full")
        self.n_var = tk.StringVar(value="4")
        self.seed_seq_var = tk.StringVar(value="0")
        self.player_kind_var = tk.StringVar(value="greedy")
        self.witch_kind_var = tk.StringVar(value="greedy")
        self.forget_a_var = tk.StringVar(value="2")
        self.forget_b_var = tk.StringVar(value="6")
        self.forget_k_var = tk.StringVar(value="1.2")
        self.tier_var = tk.StringVar(value="自定义")
        self.witch_tier_var = tk.StringVar(value="地狱")
        self.swap_var = tk.StringVar(value="0.5")
        self._syncing_tier = False
        self._syncing_witch_tier = False
        for variable in (self.forget_a_var, self.forget_b_var,
                         self.forget_k_var):
            variable.trace_add("write", self._on_forget_param_edit)
        self.swap_var.trace_add("write", self._on_witch_param_edit)

        ttk.Label(row1, text="模式").pack(side=tk.LEFT)
        mode_box = ttk.Combobox(
            row1, textvariable=self.mode_var, values=("full", "single"),
            width=7, state="readonly")
        mode_box.bind(
            "<<ComboboxSelected>>",
            lambda _event: self._on_mode_selected())
        mode_box.pack(side=tk.LEFT, padx=(2, 10))

        ttk.Label(row1, text="n").pack(side=tk.LEFT)
        n_spin = ttk.Spinbox(
            row1, textvariable=self.n_var, from_=1, to=30, width=4)
        n_spin.pack(side=tk.LEFT, padx=(2, 10))

        ttk.Label(row1, text="种子序列").pack(side=tk.LEFT)
        seed_entry = ttk.Entry(
            row1, textvariable=self.seed_seq_var, width=16)
        seed_entry.pack(side=tk.LEFT, padx=(2, 10))

        ttk.Label(row1, text="Player").pack(side=tk.LEFT)
        player_box = ttk.Combobox(
            row1, textvariable=self.player_kind_var,
            values=("greedy", "manual"), width=8, state="readonly")
        player_box.pack(side=tk.LEFT, padx=(2, 10))

        ttk.Label(row1, text="Witch").pack(side=tk.LEFT)
        witch_box = ttk.Combobox(
            row1, textvariable=self.witch_kind_var,
            values=("greedy", "manual"), width=8, state="readonly")
        witch_box.pack(side=tk.LEFT, padx=(2, 10))

        self.start_button = ttk.Button(
            row1, text="开始", command=self._on_start)
        self.start_button.pack(side=tk.RIGHT, padx=4)

        ttk.Label(row2, text="Player 难度").pack(side=tk.LEFT)
        self.tier_box = ttk.Combobox(
            row2, textvariable=self.tier_var,
            values=("自定义",) + tuple(
                tier.name for tier in player_tiers("full")),
            width=6, state="readonly")
        self.tier_box.bind(
            "<<ComboboxSelected>>",
            lambda _event: self._on_tier_selected())
        self.tier_box.pack(side=tk.LEFT, padx=(2, 12))

        ttk.Label(row2, text="Player 遗忘 a").pack(side=tk.LEFT)
        forget_a_entry = ttk.Entry(
            row2, textvariable=self.forget_a_var, width=10)
        forget_a_entry.pack(side=tk.LEFT, padx=(2, 8))

        ttk.Label(row2, text="b").pack(side=tk.LEFT)
        forget_b_entry = ttk.Entry(
            row2, textvariable=self.forget_b_var, width=4)
        forget_b_entry.pack(side=tk.LEFT, padx=(2, 8))

        ttk.Label(row2, text="k").pack(side=tk.LEFT)
        forget_k_entry = ttk.Entry(
            row2, textvariable=self.forget_k_var, width=5)
        forget_k_entry.pack(side=tk.LEFT, padx=(2, 12))

        ttk.Label(row3, text="Witch 难度").pack(side=tk.LEFT)
        self.witch_tier_box = ttk.Combobox(
            row3, textvariable=self.witch_tier_var,
            values=("自定义",) + tuple(
                difficulty.name for difficulty in WITCH_DIFFICULTIES),
            width=6, state="readonly")
        self.witch_tier_box.bind(
            "<<ComboboxSelected>>",
            lambda _event: self._on_witch_tier_selected())
        self.witch_tier_box.pack(side=tk.LEFT, padx=(2, 12))

        ttk.Label(row3, text="Witch 换牌概率").pack(side=tk.LEFT)
        swap_entry = ttk.Entry(
            row3, textvariable=self.swap_var, width=6)
        swap_entry.pack(side=tk.LEFT, padx=(2, 4))

        ttk.Label(row3, text="（0..1）", foreground="#666").pack(
            side=tk.LEFT)

        self.setting_widgets = (
            (mode_box, "readonly"),
            (n_spin, "normal"),
            (seed_entry, "normal"),
            (player_box, "readonly"),
            (witch_box, "readonly"),
            (self.tier_box, "readonly"),
            (self.witch_tier_box, "readonly"),
            (forget_a_entry, "normal"),
            (forget_b_entry, "normal"),
            (forget_k_entry, "normal"),
            (swap_entry, "normal"),
        )

    # 作用：建一侧的面板。
    # 输入：title 标题；column 左右列。
    # 输出：(state_text, log_text, io_box)。
    def _build_side(self, title, column):
        state_box = ttk.LabelFrame(
            self.body, text=f"{title} · agent 状态（val / par）")
        state_box.grid(
            row=0, column=column, sticky="nsew", padx=4, pady=(4, 2))
        state_box.columnconfigure(0, weight=1)
        state_box.rowconfigure(0, weight=1)
        state_text = self._make_text(state_box, height=4)

        io_box = ttk.LabelFrame(
            self.body, text=f"{title} · 输入 / 输出")
        io_box.grid(
            row=1, column=column, sticky="nsew", padx=4, pady=(2, 4))
        io_box.columnconfigure(0, weight=1)
        io_box.rowconfigure(0, weight=1)
        log_text = self._make_text(io_box, height=8)
        return state_text, log_text, io_box

    # 作用：建一个带横向滚动条的只读 Text。
    # 输入：parent 父容器；height 行数。
    # 输出：Text。
    def _make_text(self, parent, height):
        holder = ttk.Frame(parent)
        holder.grid(row=0, column=0, sticky="nsew")
        holder.columnconfigure(0, weight=1)
        holder.rowconfigure(0, weight=1)
        text = tk.Text(
            holder, height=height, width=1, wrap="none", font=MONO,
            state="disabled", background="#fbfbfb")
        text.grid(row=0, column=0, sticky="nsew")
        y_scroll = ttk.Scrollbar(
            holder, orient=tk.VERTICAL, command=text.yview)
        y_scroll.grid(row=0, column=1, sticky="ns")
        x_scroll = ttk.Scrollbar(
            holder, orient=tk.HORIZONTAL, command=text.xview)
        x_scroll.grid(row=1, column=0, sticky="ew")
        text.configure(
            yscrollcommand=y_scroll.set, xscrollcommand=x_scroll.set)
        return text

    # 作用：左边 Player。
    # 输入：无。
    # 输出：None。
    def _build_player(self):
        self.player_state, self.player_log, io_box = self._build_side(
            "Player", 0)
        manual = ttk.Frame(io_box)
        manual.grid(row=1, column=0, sticky="ew", padx=4, pady=4)
        ttk.Label(manual, text="手操 ind").pack(side=tk.LEFT)
        self.player_entry = ttk.Entry(manual, width=6, state="disabled")
        self.player_entry.pack(side=tk.LEFT, padx=4)
        self.player_button = ttk.Button(
            manual, text="提交位置", command=self._on_player_submit,
            state="disabled")
        self.player_button.pack(side=tk.LEFT)
        self.player_hint = ttk.Label(
            manual, text="", foreground="#666")
        self.player_hint.pack(side=tk.LEFT, padx=8)

    # 作用：右边 Witch。
    # 输入：无。
    # 输出：None。
    def _build_witch(self):
        self.witch_state, self.witch_log, io_box = self._build_side(
            "Witch", 1)
        manual = ttk.Frame(io_box)
        manual.grid(row=1, column=0, sticky="ew", padx=4, pady=4)
        manual.columnconfigure(0, weight=1)
        ttk.Label(
            manual,
            text="手操数组：第 1 行 val，第 2 行 par，空格分隔"
        ).grid(row=0, column=0, sticky="w")
        self.witch_editor = tk.Text(
            manual, height=2, width=1, wrap="none", font=MONO,
            state="disabled", background="#fbfbfb")
        self.witch_editor.grid(row=1, column=0, sticky="ew")
        editor_scroll = ttk.Scrollbar(
            manual, orient=tk.HORIZONTAL, command=self.witch_editor.xview)
        editor_scroll.grid(row=2, column=0, sticky="ew")
        self.witch_editor.configure(xscrollcommand=editor_scroll.set)
        self.witch_button = ttk.Button(
            manual, text="提交数组", command=self._on_witch_submit,
            state="disabled")
        self.witch_button.grid(row=3, column=0, sticky="e", pady=(2, 0))

    # 作用：构建纯输入输出调试页。
    # 输入：无。
    # 输出：无（返回 None）。
    def _build_io_tab(self):
        tab = ttk.Frame(self.tabs, padding=6)
        self.tabs.add(tab, text="全模式纯 I/O")
        tab.columnconfigure(0, weight=1)
        tab.rowconfigure(4, weight=1)

        setup = ttk.Frame(tab)
        setup.grid(row=0, column=0, sticky="ew")
        ttk.Label(setup, text="模式").pack(side=tk.LEFT)
        self.io_mode_var = tk.StringVar(value="classic")
        self.io_mode_box = ttk.Combobox(
            setup, textvariable=self.io_mode_var,
            values=tuple(FACTORIES), state="readonly", width=20)
        self.io_mode_box.pack(side=tk.LEFT, padx=(4, 10))
        ttk.Label(setup, text="构造参数 JSON").pack(side=tk.LEFT)
        self.io_options_var = tk.StringVar(value='{"seed": 0}')
        ttk.Entry(setup, textvariable=self.io_options_var).pack(
            side=tk.LEFT, fill=tk.X, expand=True, padx=4)
        ttk.Button(setup, text="创建 / 重置", command=self._io_create).pack(
            side=tk.LEFT, padx=(4, 0))

        self.io_command_help_var = tk.StringVar(
            value='Command JSON，例如 {"kind": "...", "payload": {}}')
        ttk.Label(tab, textvariable=self.io_command_help_var).grid(
            row=1, column=0, sticky="w", pady=(8, 2))
        command_row = ttk.Frame(tab)
        command_row.grid(row=2, column=0, sticky="ew")
        command_row.columnconfigure(0, weight=1)
        self.io_command = tk.Text(
            command_row, height=3, wrap="none", font=MONO)
        self.io_command.grid(row=0, column=0, sticky="ew")
        self.io_command.insert("1.0", '{"kind": "...", "payload": {}}')
        ttk.Button(command_row, text="发送", command=self._io_dispatch).grid(
            row=0, column=1, padx=(6, 0), sticky="ns")
        self.io_status_var = tk.StringVar(value="创建会话后发送命令")
        ttk.Label(tab, textvariable=self.io_status_var, anchor="w").grid(
            row=3, column=0, sticky="new", pady=(5, 2))

        panes = ttk.Panedwindow(tab, orient=tk.HORIZONTAL)
        panes.grid(row=4, column=0, sticky="nsew")
        tab.rowconfigure(4, weight=1)
        snapshot_box = ttk.LabelFrame(panes, text="公开快照")
        result_box = ttk.LabelFrame(panes, text="最近转换 / 命令历史")
        snapshot_box.columnconfigure(0, weight=1)
        snapshot_box.rowconfigure(0, weight=1)
        result_box.columnconfigure(0, weight=1)
        result_box.rowconfigure(0, weight=1)
        self.io_snapshot_text = self._make_text(snapshot_box, height=14)
        self.io_result_text = self._make_text(result_box, height=14)
        panes.add(snapshot_box, weight=1)
        panes.add(result_box, weight=1)

    # 作用：根据输入创建纯输入输出调试会话。
    # 输入：无。
    # 输出：无（返回 None）。
    def _io_create(self):
        try:
            self.io_session = PureIODebugSession.create_from_json(
                self.io_mode_var.get(), self.io_options_var.get())
            self.io_last_result = None
            self.io_command_help_var.set(
                "可用命令：" + ", ".join(
                    self.io_session.supported_commands()))
            self._io_refresh()
            self.io_status_var.set(
                f"{self.io_mode_var.get()} 会话已创建")
        except Exception as error:
            messagebox.showerror("纯 I/O 会话创建失败", str(error))

    # 作用：分发输入的 JSON 命令。
    # 输入：无。
    # 输出：无（返回 None）。
    def _io_dispatch(self):
        if getattr(self, "io_session", None) is None:
            messagebox.showerror("纯 I/O 命令失败", "请先创建会话")
            return
        try:
            text = self.io_command.get("1.0", "end-1c").strip()
            self.io_last_result = self.io_session.dispatch_json(text)
            self._io_refresh()
            self.io_status_var.set("命令已处理")
        except Exception as error:
            self.io_status_var.set(f"命令错误：{error}")

    # 作用：刷新纯输入输出调试页状态。
    # 输入：无。
    # 输出：无（返回 None）。
    def _io_refresh(self):
        self._set_text(self.io_snapshot_text,
                       self.io_session.snapshot_json())
        result = {
            "last_transition": getattr(self, "io_last_result", None),
            "history": self.io_session.history,
        }
        self._set_text(self.io_result_text, json.dumps(
            result, ensure_ascii=False, indent=2, default=str), see_end=True)

    # 作用：底部状态与步进控制。
    # 输入：无。
    # 输出：None。
    def _build_controls(self):
        bar = ttk.Frame(self.root, padding=(6, 5))
        bar.grid(row=2, column=0, sticky="ew")
        self.status_var = tk.StringVar(value="")
        ttk.Label(
            bar, textvariable=self.status_var, anchor="w"
        ).pack(side=tk.LEFT, fill=tk.X, expand=True)

        self.reset_button = ttk.Button(
            bar, text="重置", command=self._on_reset, state="disabled")
        self.reset_button.pack(side=tk.RIGHT, padx=2)
        self.auto_check = ttk.Checkbutton(
            bar, text="自动", variable=self.auto_var,
            command=self._toggle_auto, state="disabled")
        self.auto_check.pack(side=tk.RIGHT, padx=2)
        self.finish_button = ttk.Button(
            bar, text="完成整局", command=self._on_finish_game,
            state="disabled")
        self.finish_button.pack(side=tk.RIGHT, padx=2)
        self.turn_button = ttk.Button(
            bar, text="跑一回合", command=self._on_run_turn,
            state="disabled")
        self.turn_button.pack(side=tk.RIGHT, padx=2)
        self.step_button = ttk.Button(
            bar, text="单步", command=self._on_step, state="disabled")
        self.step_button.pack(side=tk.RIGHT, padx=2)

    # ---------- 参数 / 开始 ----------
    # 作用：启用或禁用开始前的参数控件。
    # 输入：enabled 布尔。
    # 输出：None。
    def _set_settings_enabled(self, enabled):
        for widget, state in self.setting_widgets:
            widget.configure(state=state if enabled else "disabled")
        self.start_button.configure(
            state="normal" if enabled else "disabled")

    # 作用：模式切换时刷新该模式的难度分层。
    # 输入：无。
    # 输出：None。
    def _on_mode_selected(self):
        tiers = player_tiers(self.mode_var.get())
        self.tier_box.configure(
            values=("自定义",) + tuple(tier.name for tier in tiers))
        if self.tier_var.get() != "自定义":
            self._on_tier_selected()

    # 作用：选择难度分层，填入对应的 a / b / k。
    # 输入：无。
    # 输出：None。
    def _on_tier_selected(self):
        tiers = {
            tier.name: tier
            for tier in player_tiers(self.mode_var.get())
        }
        tier = tiers.get(self.tier_var.get())
        if tier is None:
            return
        self._syncing_tier = True
        try:
            self.forget_a_var.set(str(tier.a))
            self.forget_b_var.set(str(tier.b))
            self.forget_k_var.set(f"{tier.k:g}")
        finally:
            self._syncing_tier = False

    # 作用：手动改 a / b / k 时把难度切回“自定义”。
    # 输入：trace 回调参数。
    # 输出：None。
    def _on_forget_param_edit(self, *_args):
        if self._syncing_tier:
            return
        if self.tier_var.get() != "自定义":
            self.tier_var.set("自定义")

    # 作用：选择魔女难度，填入换牌概率 / 型号旋钮。
    # 输入：无。
    # 输出：None。
    def _on_witch_tier_selected(self):
        difficulty = WITCH_DIFFICULTY_BY_NAME.get(
            self.witch_tier_var.get())
        if difficulty is None:
            return
        self._syncing_witch_tier = True
        try:
            self.swap_var.set(f"{difficulty.swap_probability:g}")
            self.witch_search = difficulty.kind == "search"
            self.witch_top_k = difficulty.top_k
            self.witch_blunder = difficulty.blunder
            self.witch_temperature = difficulty.temperature
        finally:
            self._syncing_witch_tier = False

    # 作用：手动改换牌概率时把魔女难度切回“自定义”。
    # 输入：trace 回调参数。
    # 输出：None。
    def _on_witch_param_edit(self, *_args):
        if self._syncing_witch_tier:
            return
        if self.witch_tier_var.get() != "自定义":
            self.witch_tier_var.set("自定义")

    # 作用：读取并校验参数，创建新会话。
    # 输入：无。
    # 输出：None。
    def _on_start(self):
        self._stop_auto()
        try:
            n = int(self.n_var.get())
            forget_a = int(self.forget_a_var.get())
            forget_b = int(self.forget_b_var.get())
            forget_k = float(self.forget_k_var.get())
            swap = float(self.swap_var.get())
            seeds = parse_seeds(self.seed_seq_var.get())
        except ValueError as error:
            messagebox.showerror("参数错误", f"参数格式错误：{error}")
            return
        if not 1 <= n <= 30:
            messagebox.showerror("参数错误", "n 必须在 1..30")
            return
        if forget_a < 0 or forget_b < 0 or forget_k <= 0:
            messagebox.showerror(
                "参数错误", "遗忘参数需要 a>=0、b>=0、k>0")
            return
        if not 0.0 <= swap <= 1.0:
            messagebox.showerror("参数错误", "换牌概率必须在 0..1")
            return

        self.session_settings = {
            "n": n,
            "mode": self.mode_var.get(),
            "player_kind": self.player_kind_var.get(),
            "witch_kind": self.witch_kind_var.get(),
            "forget_a": forget_a,
            "forget_b": forget_b,
            "forget_k": forget_k,
            "p_swap": swap,
            "search": getattr(self, "witch_search", False),
            "top_k": getattr(self, "witch_top_k", 1),
            "blunder": getattr(self, "witch_blunder", 0.0),
            "temperature": getattr(self, "witch_temperature", 0.0),
        }
        self.seeds = seeds
        self.random_seeds = set()
        self.seed_index = 0
        self._open_session()

    # 作用：按当前种子序列和参数打开会话。
    # 输入：无。
    # 输出：None。
    def _open_session(self):
        if not self.seeds or self.session_settings is None:
            return
        self._stop_auto()
        seed = self.seeds[self.seed_index]
        try:
            self.session = DebugSession(
                seed=seed, **self.session_settings)
        except Exception as error:
            self.session = None
            messagebox.showerror("创建失败", str(error))
            return

        self._last_waiting = None
        self._prefill_key = None
        self._set_settings_enabled(False)
        self.reset_button.configure(state="normal")
        self._clear_text()
        self._refresh()
        if self.witch_kind_is_manual:
            self._fill_witch_editor()

    # 作用：切到种子序列的下一颗。
    # 输入：无。
    # 输出：None。
    def _on_next_seed(self):
        if not self.seeds or self.session_settings is None:
            return
        if self.seed_index + 1 < len(self.seeds):
            self.seed_index += 1
        else:
            seed = self._generate_random_seed()
            self.seeds.append(seed)
            self.random_seeds.add(seed)
            self.seed_index = len(self.seeds) - 1
        self._open_session()

    # 作用：序列跑完后生成一个未用过的随机种子。
    # 输入：无。
    # 输出：种子整数。
    def _generate_random_seed(self):
        used = set(self.seeds)
        for _ in range(100):
            seed = random.randrange(0, 10 ** 9)
            if seed not in used:
                return seed
        raise RuntimeError("无法生成未使用的随机种子")

    # 作用：判断魔女端是否为手动模式。
    # 输入：无。
    # 输出：对应操作的结果；无显式结果时为 None。
    @property
    def witch_kind_is_manual(self):
        return self.session is not None and self.session.witch_kind == "manual"

    # 作用：回到未开始状态。
    # 输入：无。
    # 输出：None。
    def _on_reset(self):
        self._stop_auto()
        self.session = None
        self.session_settings = None
        self.seeds = []
        self.seed_index = 0
        self.random_seeds = set()
        self._last_waiting = None
        self._prefill_key = None
        self._set_settings_enabled(True)
        self.reset_button.configure(state="disabled")
        self.step_button.configure(state="disabled")
        self.turn_button.configure(state="disabled")
        self.finish_button.configure(
            state="disabled", text="完成整局",
            command=self._on_finish_game)
        self.auto_check.configure(state="disabled")
        self.player_entry.configure(state="disabled")
        self.player_button.configure(state="disabled")
        self.witch_editor.configure(state="disabled")
        self.witch_button.configure(state="disabled")
        self.player_hint.configure(text="")
        self._clear_text()
        self.status_var.set("设置 n / 模式 / agent / 参数后点开始")

    # 作用：清空四块文本。
    # 输入：无。
    # 输出：None。
    def _clear_text(self):
        for widget in (self.player_state, self.player_log,
                       self.witch_state, self.witch_log):
            self._set_text(widget, "")

    # ---------- 刷新 ----------
    # 作用：把会话状态画到界面。
    # 输入：无。
    # 输出：None。
    def _refresh(self):
        if self.session is None:
            return
        self._set_text(self.player_state, self.session.player_state_text())
        self._set_text(self.witch_state, self.session.witch_state_text())
        self._set_text(
            self.player_log, self.session.logs_text("player"), see_end=True)
        self._set_text(
            self.witch_log, self.session.logs_text("witch"), see_end=True)

        seed_info = f"种子 {self.session.seed}"
        if self.seeds:
            seed_info += f" ({self.seed_index + 1}/{len(self.seeds)})"
        if self.session.seed in self.random_seeds:
            seed_info += "（随机）"
        status = f"{seed_info} · 回合 {self.session.turn} · " \
                 f"{self.session.status()}"
        if self.session.done:
            status += "（已结束）"
        self.status_var.set(status)

        interactive = (not self.session.done
                       and self.session.waiting is None)
        self.step_button.configure(
            state="normal" if interactive else "disabled")
        self.turn_button.configure(
            state="normal" if interactive else "disabled")
        if self.session.done:
            self.finish_button.configure(
                text="下一局", command=self._on_next_seed,
                state="normal" if self.seeds else "disabled")
        else:
            self.finish_button.configure(
                text="完成整局", command=self._on_finish_game,
                state="normal" if interactive else "disabled")
        self.auto_check.configure(
            state="disabled"
            if (self.session.done or self.session.waiting) else "normal")
        self._set_manual_state()
        if self.session.done or self.session.waiting:
            self._stop_auto()

    # 作用：刷新手操控件。
    # 输入：无。
    # 输出：None。
    def _set_manual_state(self):
        waiting = self.session.waiting
        player_wait = waiting == "player"
        witch_wait = waiting == "witch"

        self.player_entry.configure(
            state="normal" if player_wait else "disabled")
        self.player_button.configure(
            state="normal" if player_wait else "disabled")
        self.player_hint.configure(
            text="等待玩家输入位置" if player_wait else "")
        if player_wait and self._last_waiting != "player":
            self.player_entry.delete(0, tk.END)
            self.player_entry.focus_set()

        if witch_wait:
            key = (self.session.phase, self.session.turn)
            self.witch_editor.configure(state="normal")
            if self._prefill_key != key:
                self._fill_witch_editor()
                self._prefill_key = key
            self.witch_button.configure(state="normal")
        else:
            self.witch_editor.configure(state="disabled")
            self.witch_button.configure(state="disabled")
            self._prefill_key = None
        self._last_waiting = waiting

    # 作用：把魔女当前数组填进手操编辑框。
    # 输入：无。
    # 输出：None。
    def _fill_witch_editor(self):
        if self.session is None:
            return
        text = self.session.witch_input_text()
        state = self.witch_editor.cget("state")
        self.witch_editor.configure(state="normal")
        self.witch_editor.delete("1.0", tk.END)
        self.witch_editor.insert("1.0", text)
        self.witch_editor.see("1.0")
        self.witch_editor.xview_moveto(0)
        self.witch_editor.configure(state=state)

    # 作用：设置 Text 内容并滚动。
    # 输入：widget Text；content 文本；see_end 是否滚到底。
    # 输出：None。
    def _set_text(self, widget, content, see_end=True):
        widget.configure(state="normal")
        widget.delete("1.0", tk.END)
        widget.insert("1.0", content)
        widget.configure(state="disabled")
        if see_end:
            widget.see(tk.END)
        else:
            widget.see("1.0")

    # ---------- 推进 ----------
    # 作用：单步。
    # 输入：无。
    # 输出：None。
    def _on_step(self):
        if (self.session is None or self.session.done
                or self.session.waiting):
            return
        try:
            self.session.step()
        except Exception as error:
            messagebox.showerror("调试错误", str(error))
            self._stop_auto()
            return
        self._refresh()

    # 作用：跑完本回合。
    # 输入：无。
    # 输出：None。
    def _on_run_turn(self):
        if self.session is None or self.session.done:
            return
        try:
            self.session.run_turn()
        except Exception as error:
            messagebox.showerror("调试错误", str(error))
            self._stop_auto()
            return
        self._refresh()

    # 作用：直接跑完整局。
    # 输入：无。
    # 输出：None。
    def _on_finish_game(self):
        if self.session is None or self.session.done:
            return
        try:
            self.session.run_all()
        except Exception as error:
            messagebox.showerror("调试错误", str(error))
            self._stop_auto()
            return
        self._refresh()

    # ---------- 手操提交 ----------
    # 作用：提交玩家位置。
    # 输入：无。
    # 输出：None。
    def _on_player_submit(self):
        if self.session is None or self.session.waiting != "player":
            return
        raw = self.player_entry.get().strip()
        try:
            position = int(raw)
        except ValueError:
            messagebox.showerror("输入错误", "请输入整数位置")
            return
        try:
            ok, message = self.session.submit_manual_player(position)
        except Exception as error:
            messagebox.showerror("调试错误", str(error))
            return
        self.player_entry.delete(0, tk.END)
        if not ok:
            messagebox.showerror("输入错误", message)
        self._refresh()

    # 作用：提交魔女数组。
    # 输入：无。
    # 输出：None。
    def _on_witch_submit(self):
        if self.session is None or self.session.waiting != "witch":
            return
        lines = [
            line.strip()
            for line in self.witch_editor.get("1.0", tk.END).splitlines()
            if line.strip()
        ]
        if len(lines) != 2:
            messagebox.showerror(
                "输入错误", "需要两行：第 1 行 val，第 2 行 par")
            return
        try:
            values = [int(token) for token in lines[0].split()]
            par = [int(token) for token in lines[1].split()]
        except ValueError:
            messagebox.showerror("输入错误", "数组里只能有整数")
            return
        if len(values) != self.session.size:
            messagebox.showerror(
                "输入错误",
                f"val 需要 {self.session.size} 个值（val[1]..val["
                f"{self.session.size}]）")
            return
        if len(par) != self.session.size:
            messagebox.showerror(
                "输入错误",
                f"par 需要 {self.session.size} 个值（par[1]..par["
                f"{self.session.size}]）")
            return
        try:
            ok, message = self.session.submit_manual_witch(
                [0] + values, [0] + par)
        except Exception as error:
            messagebox.showerror("调试错误", str(error))
            return
        if not ok:
            messagebox.showerror("输入错误", message)
        self._refresh()

    # ---------- 自动 ----------
    # 作用：切换自动步进。
    # 输入：无。
    # 输出：None。
    def _toggle_auto(self):
        if self.auto_var.get():
            self._schedule_auto()
        else:
            self._cancel_auto()

    # 作用：安排下一次自动步进。
    # 输入：无。
    # 输出：None。
    def _schedule_auto(self):
        if (not self.auto_var.get() or self.session is None
                or self.session.done or self.session.waiting):
            return
        self._cancel_auto()
        self.auto_after = self.root.after(AUTO_MS, self._auto_tick)

    # 作用：自动步进一次并继续。
    # 输入：无。
    # 输出：None。
    def _auto_tick(self):
        self.auto_after = None
        if not self.auto_var.get():
            return
        self._on_step()
        if (self.auto_var.get() and self.session is not None
                and not self.session.done and not self.session.waiting):
            self._schedule_auto()

    # 作用：取消已安排的自动步进。
    # 输入：无。
    # 输出：None。
    def _cancel_auto(self):
        if self.auto_after is not None:
            self.root.after_cancel(self.auto_after)
            self.auto_after = None

    # 作用：停止自动步进。
    # 输入：无。
    # 输出：None。
    def _stop_auto(self):
        self._cancel_auto()
        self.auto_var.set(False)

    # 作用：关窗。
    # 输入：无。
    # 输出：None。
    def _on_close(self):
        self._stop_auto()
        self.root.destroy()


# 作用：让 Windows 高 DPI 下 tkinter 窗口按实际像素显示。
# 输入：无。
# 输出：None。
def _enable_dpi_awareness():
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass


# 作用：入口。
# 输入：无。
# 输出：None。
def main():
    _enable_dpi_awareness()
    root = tk.Tk()
    DebugWindow(root)
    root.mainloop()


if __name__ == "__main__":
    main()
