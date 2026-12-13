from pathlib import Path
p=Path("modes/classic/judge/ports.py"); s=p.read_text(encoding="utf-8")
marker="""    def finished(self):
        return self.agent.finished()
"""
insert="""    def finished(self):
        return self.agent.finished()

    # 功能：把换牌类效果命令转给魔女 agent。
    def apply_effect(self, code):
        return self.agent.apply_effect(code)
"""
if marker not in s: raise SystemExit("marker not found")
s=s.replace(marker,insert,1)
p.write_text(s,encoding="utf-8")
print("port patched")
