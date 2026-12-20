# Agent charter: <your house>

Agents for Your Hand-Me-Down Lab, 14.5. One page. Every agent's rules file (CLAUDE.md,
GEMINI.md, AGENTS.md, project rules, a local agent's system prompt) points here.
Review it after every incident and whenever you add an agent or a tool.

Last reviewed: <YYYY-MM-DD>  ·  Agents covered: <list>

## 1. What agents may do alone
Looks, through tools that can't change anything.
- Read through the guarded SSH verbs (disk, memory, uptime, containers, unit status, journal, log tails, directory listings under allowed paths).
- Read the wiki and docs; search the offline library.
- Write the wiki, under the lock, with a log entry.
- Draft scripts, configs and runbooks for me to read.
- Summarize, triage, investigate read-only.

## 2. What agents propose and I approve
Reversible changes, each in a runbook's Fix section, applied through
`remediate.py` with a verify step and a logged yes.
- Restart a named service on a named host.
- Edit a config that's in the wiki as a canonical copy, with a diff shown first.
- Home Assistant automation edits through the safe-write loop (Chapter 8).
- <add yours>

## 3. What only I do
- Type passwords, recovery codes and new tokens (through a hidden prompt).
- Anything with sudo on: <hosts>. Agents give me a pasteable command.
- Router, firewall, VPN, DNS and Wi-Fi changes.
- Rotate keys; revoke tokens.
- Physical work.
- <add yours>

## 4. What nobody automates
With the reason, so I can tell when the reason stops being true.
| Step | Why not |
|---|---|
| Killing a process that's hung holding a lock or a write | A script can't see whether it's half-way through something |
| Restoring a backup | Unless I've asked for that restore, in words, for that backup |
| Removing Zigbee/Z-Wave devices with a generic tool | Can orphan the device from the network |
| Deleting data to make a count or a check pass | Fixes the symptom, destroys the evidence |
| <add yours> | |

## 5. How we find out
- Daily agent digest (Chapter 12): guard refusals, raw commands, hook blocks and warnings, new destinations, memory changes.
- Morning triage and follow-up (Chapter 13).
- Watchdogs that notice absence: missing reports, logs not written, jobs that stopped producing output.
- Long jobs run under timers or services; agents read their results, they don't babysit them.

## Change history
| Date | Change | What prompted it |
|---|---|---|
| | | |
