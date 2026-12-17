"""Static gate that runs on AI-written code before anything is executed.

Usage: python safety_scan.py <folder> --host api.calendly.com
"""
import argparse
import ast
import pathlib
import re
import sys

ALLOWED_IMPORTS = {"datetime", "json", "re", "time", "urllib", "requests"}
BANNED_CALLS = {"eval", "exec", "compile", "open", "__import__", "input", "breakpoint",
                "getattr", "setattr", "globals", "vars"}
WRITE_METHODS = {"post", "put", "patch", "delete", "request"}
SECRET = re.compile(r"(eyJ[A-Za-z0-9_-]{20,}|sk-[A-Za-z0-9_-]{16,}|Bearer [A-Za-z0-9._-]{20,})")
URL = re.compile(r"https?://([A-Za-z0-9.-]+)")


def scan(name, source, host):
    problems = []
    tree = ast.parse(source, name)
    for node in ast.walk(tree):
        line = getattr(node, "lineno", 0)
        modules = []
        if isinstance(node, ast.Import):
            modules = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            modules = [node.module or ""]
        problems += [(line, "import", m) for m in modules if m.split(".")[0] not in ALLOWED_IMPORTS]
        if isinstance(node, ast.Call):
            target = node.func
            if isinstance(target, ast.Name) and target.id in BANNED_CALLS:
                problems.append((line, "banned call", target.id))
            if isinstance(target, ast.Attribute) and target.attr in WRITE_METHODS:
                owner = ast.unparse(target.value)
                if "session" in owner or owner == "requests":
                    problems.append((line, "write request", f"{owner}.{target.attr}"))
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            if SECRET.search(node.value):
                problems.append((line, "secret in code", node.value[:8] + "..."))
            problems += [(line, "host", h) for h in URL.findall(node.value) if h != host]
    return [f"{name}:{line} {kind}: {what}" for line, kind, what in problems]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder")
    parser.add_argument("--host", required=True)
    options = parser.parse_args()
    found = []
    files = sorted(pathlib.Path(options.folder).glob("*.py"))
    for file in files:
        found += scan(file.name, file.read_text(), options.host)
    print("\n".join(found) if found else f"clean: {len(files)} files, host {options.host}, read-only")
    sys.exit(1 if found else 0)
