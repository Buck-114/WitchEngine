from pathlib import Path
p=Path("modes/classic/judge/judge.py"); s=p.read_text(encoding="utf-8")
marker="""    # 功能：玩家给 ind、魔女交数组、评测机返回值的快捷写法。
"""
insert="""    # 功能：接收换牌类效果命令。
    # 协议：第一个字符必须是 ``s``，第二个字符是操作码，后面是参数。
    # 目前支持 ``("s", "swap", a, b)``。
    def apply_effect(self, code):
        if not code or code[0] != "s":
            raise IllegalInput(f"未知效果标识：{code!r}")
        if len(code) < 2:
            raise IllegalInput("效果命令缺少操作码")
        opcode = code[1]
        if opcode == "swap":
            if len(code) != 4:
                raise IllegalInput(f"swap 需要两个位置：{code!r}")
            return self.swap_positions(code[2], code[3])
        raise IllegalInput(f"未知效果操作码：{opcode!r}")

    # 功能：交换两张未取走牌的位置，不动 par 结构。
    def swap_positions(self, first, second):
        if self.board is None:
            raise IllegalInput("还没有牌桌")
        if first == second:
            raise IllegalInput("不能交换同一个位置")
        for position in (first, second):
            if not self.board.is_playable(position):
                raise IllegalInput(f"位置 {position} 不在场上")
        values = list(self.board.values)
        values[first], values[second] = values[second], values[first]
        self.board = Board(values, list(self.board.par))
        return self.board

    # 功能：玩家给 ind、魔女交数组、评测机返回值的快捷写法。
"""
if marker not in s: raise SystemExit("marker not found")
s=s.replace(marker,insert,1)
p.write_text(s,encoding="utf-8")
print("judge patched")
