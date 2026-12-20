# Always ask: actions that need my yes

Agents for Your Hand-Me-Down Lab, 7.1–7.2. This is the human version of the `ask` list in
`settings.json`. When a new MCP server or tool arrives, read its tool list against
this page, not against the JSON, and add rules for anything that fits a line below.

The test for every line: **can this be undone, and would I notice if it happened?**
If the answer to either is no, it's on this page.

## Always ask

| Action | Why | Example rules |
|---|---|---|
| Any raw shell on another machine | The named tools can't do harm; this one can do anything | `mcp__ssh-homelab__ssh_run_raw` |
| Anything that sends a message or data outside the house | Mail, chat, SMS, webhooks and POSTs are the "send" half of every leak | `Bash(sendmail:*)`, `Bash(curl -X POST:*)`, `Bash(curl -d:*)`, a new server's `send_*` tools |
| Sharing a file, or changing who can see it | Sharing is a leak with a link | `mcp__Google_Drive__share_file` |
| Deleting or trashing anything | Deletes are the hardest thing to notice and undo | every `remove_*`, `delete_*`, `trash_*` tool; `Bash(rm:*)` |
| Firewall, port forwards, VPN, DNS, Wi-Fi, accounts on the network controller | Silent until it matters; can cut off the agent's access and mine | every write tool on the network controller's server |
| Restarting or updating Home Assistant, backups, add-ons, integrations | Loud for everyone in the house; updates can't always be rolled back | `ha_restart`, `ha_manage_updates`, `ha_manage_backup` |
| Restarting or stopping a service | Reversible, but should never surprise anyone | `Bash(systemctl restart:*)`, `Bash(systemctl stop:*)` |
| Anything with `sudo`, `launchctl`, or that changes how a machine starts | System-wide and persistent | `Bash(sudo:*)`, `Bash(launchctl:*)` |
| Pushing to a remote repository | Publishing; a public repo can't be un-pushed | `Bash(git push:*)` |
| Spending money or credits | Obvious, and easy to miss inside a tool | any paid generation or purchase tool |

## Never (deny, not ask)

| Action | Why |
|---|---|
| `sudo -n` | Nobody can answer it; hand me the command instead (6.3) |
| Reading SSH keys, credential files, `.env` files | The model never sees a key (Chapter 11) |

## Known gaps, written down on purpose

- **Home Assistant `call_service`** turns on a lamp and unlocks a door with the same tool. A rule can't tell them apart. Locks, alarms and garage doors stay out of the agent's exposed entities instead.
- **Commands inside `ssh`** aren't seen by `Bash(...)` rules: the rule sees `ssh`. The far-end guard (Chapter 5) is the control there.
- **Other spellings.** `curl -d` is on the list; `wget --post-data`, `python -c 'requests.post(...)'` and `nc` aren't. Patterns match spellings, not intent.

## Review

| Date | Change | Why |
|---|---|---|
| | | |
