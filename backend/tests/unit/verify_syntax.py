"""Verify all modified/new Python files parse correctly."""
import ast
import sys

files = [
    "app/models/conversation_state.py",
    "app/services/idempotency_service.py",
    "app/ai/conversation_orchestrator.py",
    "app/ai/nvidia_llm_client.py",
    "app/routers/whatsapp.py",
    "app/services/conversation_service.py",
    "app/core/config.py",
]

all_ok = True
for f in files:
    path = f"C:/Users/nikhil.ronadamath/OneDrive - Accenture/Desktop/Real-estate_CRM Automation/backend/{f}"
    try:
        with open(path) as fh:
            ast.parse(fh.read())
        print(f"OK: {f}")
    except SyntaxError as e:
        print(f"SYNTAX ERROR: {f}: {e}")
        all_ok = False
    except FileNotFoundError:
        print(f"NOT FOUND: {f}")
        all_ok = False

if all_ok:
    print("\nAll files parse correctly!")
else:
    print("\nSome files have errors!")
    sys.exit(1)