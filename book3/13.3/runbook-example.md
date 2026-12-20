---
runbook: digest-timer-stopped
hosts: [ids]
last_used: 2026-12-01
---

# Runbook: the agent digest didn't arrive because its timer stopped

Agents for Your Hand-Me-Down Lab, 13.3. A filled-in example of runbook-template.md.

## Trigger
> "ids: no agent digest this morning; agent-digest.timer inactive"

## Checks (read-only)
1. `systemctl --user is-active agent-digest.timer` on `ids`: expect `inactive`
2. `systemctl --user is-enabled agent-digest.timer` on `ids`: expect `enabled`
   (enabled but inactive means it was stopped, not removed)
3. `journalctl --user -u agent-digest.service -n 20` on `ids`: expect no error from
   the last run. If the last run failed, stop: this is a different problem.

## Fix
```
host: ids
user: tom   (sudo? no)
commands:
  - systemctl --user start agent-digest.timer
```

## Verify
Now, and again tomorrow morning.
- `systemctl --user is-active agent-digest.timer`: expect `active`
- `systemctl --user list-timers agent-digest.timer --no-pager`: expect a NEXT time tomorrow

## Rollback
- `systemctl --user stop agent-digest.timer`

## Never
- Never edit the unit or timer file to "fix" this. If the schedule is wrong, that's a change for me.
- Never run the digest by hand with different arguments to make up the missed day.

## History
| Date | Item | Outcome |
|---|---|---|
| 2026-12-01 | timer inactive after a reboot test | started; digest arrived next morning |
