# Errata and updates

Corrections to *Hand-Me-Down Homelab*, newest first. Your edition is on the
copyright page (for example "Version 1.0.3 · December 2026"). If something in the book
doesn't match what you see, check here, then the section's playbook, then
the project's own documentation.

Each entry: edition affected · section · what was wrong · what's right.
Playbook and script fixes are in this repository's history and release
notes rather than here, unless the book's text was wrong too.

## Fixed in 1.0.3 (December 2026)

These affect editions 1.0 and 1.0.2.

- **9.3, dipole antenna** · The book gave about 55 cm per element for the 2 m
  amateur band. A quarter wavelength there is about 52 cm.
- **11.1, network scanner** · The book said the scan runs as root "so it gets
  MAC addresses from ARP". More exactly: nmap needs raw-socket privileges to
  send ARP, and root is one way to give it those (the `cap_net_raw` capability
  is another). Hosts on routed subnets return no MAC address that way at all.
- **11.2, Suricata on old hardware** · The packaged Suricata can crash at once
  with `Illegal instruction` on a processor without SSE4.2. Build it from
  source there. The playbook's Gotchas section has the check.

Updates, where the lab changed or the text was made clearer:

- **1.1, Chapter 11 and the Afterword** · The intrusion sensor moved from the
  Raspberry Pi 5 to the 2009 Mac mini in November 2026. A Pi 5 still works.
- **6.1, Pi-hole** · Rewritten to explain DNS from the start, with the commands
  for pausing blocking and for finding out what was blocked.
- **7.5, photo editor** · Now has its Get it line and playbook.
- **Last page** · Points to the next book in the series.

## Before 1.0

Corrections made while the book was being written are in the text itself.
