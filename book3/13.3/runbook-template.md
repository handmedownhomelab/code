---
runbook: <short-name>            # the name proposals and the triage hint use
hosts: [<host>, ...]             # where this runbook may be applied
last_used: <YYYY-MM-DD>
---

# Runbook: <what goes wrong, in plain words>

Agents for Your Hand-Me-Down Lab, 13.3. A runbook is instructions for a tired person and
the list of things an agent may propose about this problem. Anything not
written here is "not in a runbook": the agent reports and stops.

## Trigger
The alert or report item this answers, in words a model can match:
> e.g. "lmstudio: logrotate collision; *.backup files piling up in /var/log/frigate"

## Checks (read-only)
Each with what "yes, it's this" looks like.
1. `<tool or command>` on `<host>`: expect `<what confirms it>`
2. ...

If any check doesn't confirm, stop: this runbook doesn't apply.

## Fix
The exact change. Host, user, commands. Reversible changes only; anything else
goes under Never or stays with the human.
```
host: <host>
user: <user>   (sudo? yes/no; if yes, the human runs it from a pasteable command)
commands:
  - <command 1>
  - <command 2>
```

## Verify
How to tell it worked, and when to look (some fixes only show at the next timer run).
- `<command>`: expect `<result>`

## Rollback
What to do if Verify fails. Not run automatically: it's a second decision.
- `<command>`

## Never
Things that look like fixes for this alert and aren't.
- e.g. "Never edit sshd_config from a triage report without `sshd -t` first and a second session open."

## History
| Date | Item | Outcome |
|---|---|---|
| | | |
