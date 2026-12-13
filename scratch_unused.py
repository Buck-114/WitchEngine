import re, pathlib, sys
sys.path.insert(0,".")
from game import metrics
text="\n".join(p.read_text(encoding="utf-8") for p in pathlib.Path("game").glob("*.py"))
for key in metrics.LAYOUT:
    n=len(re.findall(r'L\[\s*["\']'+re.escape(key)+r'["\']\s*\]', text))
    if n==0:
        print(key)
