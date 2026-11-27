# Phase 2 – Team Contributions (Lost Packets)

| Member | Mac / role | Phase 2 work | Repo commits |
|---|---|---|---|
| Riya Garg | Mac 1 – primary DNS, test client, standby edge | Rebuilt primary dnsmasq with TTL 30 + upstream forwarding; ran DNS failover and record-change tests (Ext A, B); isolation test from a non-edge client (Ext C); set up standby nginx `edge2` and performed the DNS cutover (Ext E); fixed local firewall blocking DNS | Mac 1 configs, troubleshooting runbook (Ext F), Mac 1 evidence |
| Vanshika Yadav | Mac 2 – main edge, main test client | Tuned nginx failover (`max_fails`, `proxy_next_upstream`), added `X-Edge`; ran Ext D failover and 502 tests; captured A, B, C, D, E client evidence; supplied config + certificate for the standby edge; diagnosed stale nginx process | Mac 2 config, final report, evidence index, contributions, README |
| Nitanshu Goyal | Mac 3 – Backend A | Diagnosed managed-Mac firewall blocking `node`; replaced backends with Python `http.server`; wrote and rolled back pf isolation rules (Ext C); stopped/restarted Backend A for Ext D | Backend code, Mac 3 pf ruleset + rollback, architecture doc |
| Krish Garg | Mac 4 – Backend B, backup DNS | Built backup dnsmasq (Ext A) and mirrored record changes; ran Backend B; wrote and rolled back pf rules for port 3002 (Ext C) | Mac 4 backup DNS + pf + backend, viva prep, presentation |

All four members took part in Ext F troubleshooting practice and the live demo.
