# Phase 2 Viva Prep

Owner: Krish Garg · Every member should be able to answer all of these.

| Topic | Question | Short answer |
|---|---|---|
| A | How does the client use the backup DNS? | It lists two resolvers; if the first doesn't reply within the timeout, it asks the second. |
| A | DNS failure vs app failure? | DNS failure: name doesn't resolve at all. App failure: name resolves but the TCP connection is refused or nginx returns 502. |
| A | Why did 8.8.8.8 on the client break our names? | 8.8.8.8 answered NXDOMAIN for our private zone; that answer is final, so our servers were never asked. |
| B | What does TTL 30 mean? | Clients may cache the answer for 30 s; after a change they converge within 30 s. |
| B | Why lower TTL before a migration? | So old answers expire quickly once the record is switched. |
| B | Why can `dig` show the new IP while the system shows the old? | `dig` asks the server directly; apps use the OS cache (mDNSResponder) until TTL expiry or a flush. |
| C | What does each pf rule do? | Allow loopback; allow TCP to the backend port only from 10.7.7.183; drop all other TCP to that port. `quick` = stop at first match. |
| C | Why does the edge still work? | The edge's source IP is the allowed one; clients only talk to the edge on 443. |
| C | How do you undo it safely? | Reload the original `pf.conf` and `pfctl -d`; a backup copy was made first. |
| D | How does nginx detect a dead backend? | Passively: a connect error/timeout marks it failed (`max_fails=1`) for 5 s; `proxy_next_upstream` retries on the other. |
| D | Why 502 when both are down? | nginx is up but has no upstream to forward to: Bad Gateway. |
| D | Single point of failure? | The nginx edge on Mac 2. Fix: second edge + floating IP (VRRP/keepalived) or DNS failover. |
| E | How does the cutover work? | Point the A record at the standby edge; clients follow within the TTL or immediately after a cache flush. |
| E | Why the same certificate on both edges? | The client checks the cert matches `app.team1.test`; a different cert would fail TLS. |
| E | Risk we found? | Only the primary DNS was updated; if it had failed, the backup would have sent clients to the old edge. |
| F | Troubleshooting order? | `dig` (DNS) → `ping` (IP) → `nc -vz` (TCP) → `openssl s_client` (TLS) → `curl -v` + nginx `error.log` (HTTP). |
| F | Why Python backends? | College-managed firewall blocked `node` and the setting is locked; Python was allowed. |
| F | Refused vs timed out? | Refused = host reachable but nothing listening on the port. Timed out = packets dropped (firewall) or host unreachable. |
