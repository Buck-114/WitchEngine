from pathlib import Path
p=Path("modes/classic/agent/greedy/witch/base.py"); s=p.read_text(encoding="utf-8")
marker="""    # 功能：回合头交数组。
    def open_turn(self):
"""
insert="""    # 功能：接收换牌类效果命令。
    # 协议：``("s", "swap", a, b)``；标识符 ``s`` 后才看操作码。
    def apply_effect(self, code):
        if not code or code[0] != "s":
            raise ValueError(f"未知效果标识：{code!r}")
        if len(code) < 2:
            raise ValueError("效果命令缺少操作码")
        if code[1] == "swap":
            if len(code) != 4:
                raise ValueError(f"swap 需要两个位置：{code!r}")
            self.swap_positions(code[2], code[3])
            return
        raise ValueError(f"未知效果操作码：{code[1]!r}")

    # 功能：交换两张未取走牌的位置。
    def swap_positions(self, first, second):
        if first == second:
            raise ValueError("不能交换同一个位置")
        for position in (first, second):
            if position in self.removed:
                raise ValueError(f"位置 {position} 已取走")
        self._swap(first, second)

    # 功能：回合头交数组。
    def open_turn(self):
"""
if marker not in s: raise SystemExit("marker not found")
s=s.replace(marker,insert,1)
p.write_text(s,encoding="utf-8")
print("witch patched")
