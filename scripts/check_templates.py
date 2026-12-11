"""Static sanity check (no Django needed): balanced template tags and valid {% url %} names."""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAIRS = {"if": "endif", "for": "endfor", "block": "endblock", "with": "endwith", "regroup": None}
names = {"set_language"}
for app in ("core", "accounts", "appointments", "awareness"):
    text = (ROOT / app / "urls.py").read_text()
    ns = re.search(r'app_name\s*=\s*"(\w+)"', text).group(1)
    names |= {f"{ns}:{n}" for n in re.findall(r'name="(\w+)"', text)}

errors = 0
for path in sorted((ROOT / "templates").rglob("*.html")):
    src = path.read_text()
    stack = []
    for m in re.finditer(r"{%\s*(\w+)([^%]*)%}", src):
        tag, rest = m.group(1), m.group(2)
        if tag in ("if", "for", "block", "with"):
            stack.append(tag)
        elif tag in ("endif", "endfor", "endblock", "endwith"):
            if not stack or "end" + stack[-1] != tag:
                print(f"{path.name}: unexpected {tag} (open: {stack})"); errors += 1
            else:
                stack.pop()
        elif tag == "url":
            n = re.match(r"\s*['\"]([\w:]+)['\"]", rest)
            if n and n.group(1) not in names:
                print(f"{path.name}: unknown url name {n.group(1)}"); errors += 1
    if stack:
        print(f"{path.name}: unclosed {stack}"); errors += 1
print("template check:", "OK" if not errors else f"{errors} problem(s)")
sys.exit(1 if errors else 0)
