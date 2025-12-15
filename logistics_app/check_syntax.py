import sys
import traceback

try:
    with open("app.py", "r", encoding="utf-8") as f:
        source = f.read()
    compile(source, "app.py", "exec")
    print("Syntax OK")
except SyntaxError as e:
    print(f"Syntax Error: {e}")
    print(f"Line {e.lineno}: {e.text}")
    traceback.print_exc()
except Exception as e:
    print(f"Error: {e}")
    traceback.print_exc()
