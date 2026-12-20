# Threat model worksheet: one page per agent

Agents for Your Hand-Me-Down Lab, Chapter 1 and Appendix A. Fill in before connecting a new
agent or tool, and again after any incident involving it.

## The agent
- Name and where it runs (client, machine, user account):
- Who starts it (me in a chat / a timer / a message from outside / another agent):
- Model (cloud or local; what the provider keeps):

## 1. What can it reach?
| Tool or key | Reaches | As which user | Read or write | Limited by |
|---|---|---|---|---|
| | | | | |

Indirect reach (what those tools can reach in turn; the worst one):

## 2. What does it read that someone else wrote?
- [ ] Log lines, journal entries, alert mail, IDS payloads
- [ ] Web pages, search results, documents, wiki pages others can edit
- [ ] File names, network names, device names, calendar entries, messages
- [ ] The output of every command it runs

Injection paths (could a stranger put words there?):

## 3. What can it change?
| Change | Reversible? | Bin (look / reversible / hard to undo / not automated) | Gate (allow / always-ask / hook / guard / nobody) |
|---|---|---|---|
| | | | |

## 4. Who notices?
- Where its tool calls are logged, and whether I read that log:
- What alerts if it does something new:
- What alerts if it stops:

## Blast radius
If this agent did the worst thing its tools allow, what breaks, and who sees it?

>

(If the answer is "everything, and nobody": go back to question 1 and take something away.)

## Review
| Date | What changed | Why |
|---|---|---|
| | | |
