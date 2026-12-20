# Agents for Your Hand-Me-Down Lab: errata and tool drift

Agent tools change monthly. This file records what has changed since the
book went to print, and what was wrong in it. Newest first.

Each entry: date, the section it affects, what changed, what to do instead.

## Tool drift

Areas most likely to move, and where the book depends on them:

- **Python MCP SDK** (3.1, Appendix B): tested with 2.3.0; `requirements.txt`
  pins `mcp>=2.3,<3`. A 3.x release may rename classes again.
- **Claude Code settings and hooks** (Chapters 6 and 7, Appendix C): written
  for 2.1.295 or later (`onFailure`, hook `timeout`). Check the hook input
  fields and the settings file locations if a hook stops firing.
- **Transcript and config locations** (11.3): where each agent keeps its
  session transcripts and MCP configs. `keyscan.py` lists the paths it reads.

## Corrections

None yet.
