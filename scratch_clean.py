import re
from pathlib import Path
p = Path("game/metrics.py")
s = p.read_text(encoding="utf-8")
keys = ["chat.btn_w","chat.btn_h","chat.gap","net.next_y",
        "room.panel_w","room.panel_h","room.panel_dx","room.panel_y",
        "room.member_y","room.member_step"]
for key in keys:
    s = re.sub(r'^\s*"' + re.escape(key) + r'":.*\n', '', s, flags=re.M)
p.write_text(s, encoding="utf-8")
print("removed", keys)
