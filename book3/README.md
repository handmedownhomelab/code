# Agents for Your Hand-Me-Down Lab: companion files

Scripts, templates and playbooks from *Agents for Your Hand-Me-Down Lab: Running AI agents and MCP in your homelab without handing over the keys* (Book 3). Folders are named after the book's sections; the book's Appendix F is the same index.

New: [Agents for Your Hand-Me-Down Lab](https://leanpub.com/agents-for-your-hand-me-down-lab) is on Leanpub. [Watch the trailer](https://youtu.be/5zoJj4jiLe0).

| Folder | Section | What's in it |
|---|---|---|
| [`2.4/`](2.4/) | 2.4 An inventory script, and configs under version control | `mcp-inventory.py`: every MCP server each AI client on the machine can load, secrets masked |
| [`3.1/`](3.1/) | 3.1 The smallest useful server | `docs_mcp.py`: a read-only MCP server over a folder of notes |
| [`3.2/`](3.2/) | 3.2 Running it as a locked-down service | the hardened systemd unit and the nginx front door with a rate limit |
| [`3.3/`](3.3/) | 3.3 Test it before any AI touches it | `mcptest.py`: calls every tool, good and bad arguments, before any client |
| [`4.2/`](4.2/) | 4.2 Named read-only tools | `ssh_mcp.py`: named SSH verbs, a fixed host table, output wrapped as untrusted |
| [`5.1/`](5.1/) | 5.1 Forced-command guards | `mcp-guard.sh`: the guard on the far end of every key, and its tests |
| [`6.3/`](6.3/) | 6.3 Four rules, enforced | `pretool-guard.py`: a PreToolUse hook that blocks and says why, and its tests |
| [`7.1/`](7.1/) | 7.1 Allow, ask and deny | a permissions example and the always-ask list in plain English |
| [`8.4/`](8.4/) | 8.4 Dry run by default, read back and a way back | `ha_automation_write.py`: a safe write to Home Assistant, with a mock to test against |
| [`9.4/`](9.4/) | 9.4 Red-teaming your own tools | the injection pack and `run_pack.py` (Appendix D) |
| [`10.3/`](10.3/) | 10.3 Blocking outbound traffic at the firewall | the sandbox egress table and the name-lookup lockdown |
| [`10.5/`](10.5/) | 10.5 A gate that fails closed | `sbx-gate`, its sshd drop-in, the key installer, resource limits and tests |
| [`11.2/`](11.2/) | 11.2 The broker pattern | a broker that holds one token so the model never sees it |
| [`11.3/`](11.3/) | 11.3 Scanning AI configs and transcripts for keys | `keyscan.py`: finds secrets without printing them |
| [`12.1/`](12.1/) | 12.1 Log every guard verb and every hook block | `agent-digest.py`: the daily what-did-my-agents-do mail |
| [`13.1/`](13.1/) | 13.1 The morning triage, in a page | the triage report schema |
| [`13.2/`](13.2/) | 13.2 Following up: the second session | the `homelab-triage` skill and `suricata-flow.sh` |
| [`13.3/`](13.3/) | 13.3 Runbooks are allowlists | a runbook template and a filled-in example |
| [`13.4/`](13.4/) | 13.4 Propose, then apply on yes | `remediate.py`: applies a runbook fix only on a typed yes |
| [`14.5/`](14.5/) | 14.5 An agent charter for your house | a one-page charter template |
| [`A/`](A/) | Appendix A | the threat-model worksheet |
| [`B/`](B/) | Appendix B | an MCP server skeleton |

## Also here

- **[`playbooks/`](playbooks/)**: 14 playbooks, each a build for your AI assistant to carry out on your own network. Each one's header says how it was tested, and says **Not tested** where a test machine couldn't stand in.
- **[`requirements.txt`](requirements.txt)**: the Python MCP SDK pin (`mcp>=2.3,<3`); everything was tested with 2.3.0.
- **[`ERRATA.md`](ERRATA.md)**: what has changed in the agent tools since the book was written.

## Before you run anything

- **Read it first, and read a playbook before you hand it to your AI.** That's what the book is about.
- **Addresses, host names and the user `tom` are the book's examples.** Use your own.
- **Try anything new on a throwaway VM.** The sandbox and red-team files in particular are for your own test machines.

MIT, like the rest of this repository.
