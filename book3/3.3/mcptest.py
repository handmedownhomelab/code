#!/usr/bin/env python3
"""mcptest.py: test an MCP server directly, before any AI touches it.

Agents for Your Hand-Me-Down Lab, section 3.3. Connects the way any client would, lists the
tools, calls each test case, and prints what comes back. A test case can say
what the result must contain (expect) or must not contain (reject), so the
script doubles as a regression test: it exits 1 if any check fails.

  # a stdio server
  python3 mcptest.py --stdio "python3 docs_mcp.py" --cases cases.json
  # an HTTP server
  python3 mcptest.py --url http://docs.home.arpa/mcp --cases cases.json
  # quick look: just list tools
  python3 mcptest.py --url http://127.0.0.1:8091/mcp

cases.json is a list of {"tool": ..., "args": {...}, "expect": "...", "reject": "..."}.
Requires the official Python MCP SDK 2.x.
"""
import argparse, asyncio, json, os, shlex, sys
from mcp import Client, StdioServerParameters

def text_of(result) -> str:
    parts = []
    for c in getattr(result, "content", []) or []:
        parts.append(getattr(c, "text", None) or str(c))
    return "\n".join(parts)

async def run(target, cases, show):
    failures = 0
    async with Client(target) as client:
        tools = await client.list_tools()
        names = [t.name for t in tools.tools]
        print("TOOLS:", names)
        for case in cases:
            tool, args = case["tool"], case.get("args", {})
            print(f"=== {tool} {args}")
            if tool not in names:
                print("  FAIL: no such tool"); failures += 1; continue
            out = text_of(await client.call_tool(tool, args))
            print("\n".join(out.splitlines()[:show]) + ("\n…" if len(out.splitlines()) > show else ""))
            if "expect" in case and case["expect"] not in out:
                print(f"  FAIL: expected to contain {case['expect']!r}"); failures += 1
            if "reject" in case and case["reject"] in out:
                print(f"  FAIL: must not contain {case['reject']!r}"); failures += 1
    print(f"\n{len(cases)} case(s), {failures} failure(s)")
    return failures

def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--stdio", help="command line that starts the server")
    g.add_argument("--url", help="Streamable HTTP URL, e.g. http://host/mcp")
    ap.add_argument("--cases", help="JSON file of test cases")
    ap.add_argument("--show", type=int, default=8, help="lines of each result to print")
    a = ap.parse_args()
    if a.stdio:
        argv = shlex.split(a.stdio)
        target = StdioServerParameters(command=argv[0], args=argv[1:], env=dict(os.environ))
    else:
        target = a.url
    cases = json.load(open(a.cases)) if a.cases else []
    sys.exit(1 if asyncio.run(run(target, cases, a.show)) else 0)

if __name__ == "__main__":
    main()
