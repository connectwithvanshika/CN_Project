# Lost Packets – CN Project Phase 2 Final Report

Team: Riya Garg (Mac 1), Vanshika Yadav (Mac 2), Nitanshu Goyal (Mac 3), Krish Garg (Mac 4).
All Phase 2 extensions (A–E) were demonstrated live on 26 Nov 2026 on the college LAN.

## 1. Summary and final topology

Phase 2 adds redundancy at every layer of the Phase 1 setup: a backup DNS server, health-checked backend failover, port isolation with pf, and a standby edge reached by a DNS cutover. All tests passed on the college LAN (10.7.0.0/19, gateway 10.7.0.1).

| Mac | Owner | IP (final) | Phase 2 role |
|---|---|---|---|
| Mac 1 | Riya Garg | 10.7.26.208 | Primary DNS (dnsmasq), test client, standby edge `edge2` (nginx) |
| Mac 2 | Vanshika Yadav | 10.7.7.183 | Main edge `edge1` (nginx, TLS, load balancer), main test client |
| Mac 3 | Nitanshu Goyal | 10.7.11.228 | Backend A, port 3001 |
| Mac 4 | Krish Garg | 10.7.2.69 | Backend B, port 3002; backup DNS (dnsmasq) |

Domain: `app.team1.test`, `api.team1.test`, TTL 30 s. Clients use 10.7.26.208 (primary) then 10.7.2.69 (backup).

```text
Client ──DNS (UDP 53)──> Mac 1 primary dnsmasq ──(if down)──> Mac 4 backup dnsmasq
   │                         └─ other names forwarded to 8.8.8.8
   │  app.team1.test = 10.7.7.183
   └──HTTPS (TCP 443)──> Mac 2 nginx edge1 ──HTTP──> Mac 3 Backend A :3001
                               │                 └──> Mac 4 Backend B :3002
          (DNS cutover) ──> Mac 1 nginx edge2 ── same two backends
```

## 2. What changed from Phase 1

| Area | Phase 1 | Phase 2 |
|---|---|---|
| DNS | One dnsmasq server on Mac 1 | Primary on Mac 1 + backup on Mac 4 with identical records; clients list both |
| DNS records | Static records | `host-record` with TTL 30 s |
| DNS upstream | — | `server=8.8.8.8`; clients no longer list 8.8.8.8 |
| nginx upstream | `max_fails=2 fail_timeout=10s`, retry on `error timeout http_502` | `max_fails=1 fail_timeout=5s`, retry also on `http_503`, `proxy_connect_timeout 2s` |
| Edge identity | — | `X-Edge: edge1` on Mac 2, `edge2` on the standby |
| Standby edge | None | nginx with the same config and certificate on Mac 1 |
| Backends | Node.js on Mac 3 and Mac 4 | Python `http.server` (`backend.py`) on the same ports, JSON + `X-Backend` header |
| Firewall | Off | pf ruleset `pf.cn.conf` on both backends (allow only Mac 2), then rolled back |
| IPs | 10.7.19.168 / 10.7.14.3 / 10.7.6.33 / 10.7.20.243 | 10.7.26.208 / 10.7.7.183 / 10.7.11.228 / 10.7.2.69 (new DHCP leases) |

The lab Macs are college-managed. Their application firewall set `node` to "Block incoming connections" and the setting is locked, so the Node backends could not be reached from other Macs. Python was already allowed, so the backends were rewritten as a small Python HTTP server with the same `/api/status` endpoint. The standby edge went on Mac 1 for the same reason.

## 3. Extension results

| Ext | Test | Time (IST) | Result |
|---|---|---|---|
| A | Baseline lookup from Mac 2 | 22:47:19 | `SERVER: 10.7.26.208`, answer 10.7.7.183, TTL 30 |
| A | Primary dnsmasq stopped, lookup again | 22:47:59 | `SERVER: 10.7.2.69`, same answer — pass |
| B | Lookup before change | 22:49:07 | 10.7.7.183, TTL 30, from primary |
| B | Record changed to 10.7.11.228 | ~22:50 | `dig` and system cache both returned 10.7.11.228; record reverted |
| D | Both backends up, 6 requests | 23:20:58 | B, B, A, B, A, B — pass |
| D | Backend A stopped | 23:21:52 | 6 × B, no errors — pass |
| D | Backend A restarted | 23:22:18 | B, B, A, B, A, B — pass |
| D | Both backends stopped | ~23:23 | HTTP 502 — pass |
| C | Direct access from Mac 1 with pf on | 23:30 | Both ports timed out after 3006 ms — pass |
| C | Access through the edge from Mac 1 | 23:30:28 | JSON from Backend A — pass |
| C | Direct access from Mac 2 (allowed) | 23:30:55 | JSON from A and B — pass |
| C | After rollback, direct from Mac 1 | 23:31:47 | JSON from A and B — pass |
| E | Standby edge via `--resolve` to Mac 1 | ~23:38 | HTTP/2 200, `x-edge: edge2` |
| E | Before cutover | ~23:39 | `x-edge: edge1` |
| E | After cutover with Mac 2 nginx stopped | ~23:40 | DNS 10.7.26.208, HTTP/2 200, `x-edge: edge2` — pass |
| E | Restored | ~23:41 | `x-edge: edge1` |

**Ext A – Backup DNS.** A second dnsmasq on Mac 4 serves the same `host-record` entries as the primary on Mac 1, and every client lists 10.7.26.208 then 10.7.2.69. With the primary stopped, the same query was answered by 10.7.2.69 with the same IP. DNS failure and application failure look different: when DNS fails the name does not resolve at all; when the application fails the name resolves but the connection is refused or nginx returns 502.

**Ext B – TTL and controlled record change.** Both names carry a 30-second TTL, visible in the `dig` answer. Changing the record on the primary to 10.7.11.228 made new queries return the new IP. We did not capture a stale cached answer because our previous lookup was older than 30 s, so the cache had already expired. A client that resolved within 30 s before the change would keep the old IP until the TTL expired or the cache was flushed (`dscacheutil -flushcache; killall -HUP mDNSResponder`). A short TTL is what makes a planned cutover converge quickly.

**Ext C – Service isolation with pf.** Each backend loaded `/etc/pf.cn.conf`: the stock macOS rules plus three rules — allow loopback, allow TCP to its port only from the edge (10.7.7.183), drop everything else to that port. From Mac 1 direct requests timed out after 3 s while requests through the edge still worked; from Mac 2 the backends answered directly. A backup of `pf.conf` was kept and `pfctl -f /etc/pf.conf && pfctl -d` restored open access.

**Ext D – Backend failover.** nginx marks a backend failed after one error (`max_fails=1`) for 5 s and retries on the other backend on error, timeout, 502 or 503. Requests were shared between A and B; with A stopped all six went to B with no client errors; sharing resumed when A returned; with both stopped nginx returned 502. Both backend logs show the same pattern at the same timestamps.

**Ext E – Standby edge and DNS cutover.** A second nginx with the same config and certificate (header `edge2`) ran on Mac 1. Before the cutover the client reached `edge1`. We changed `app.team1.test` to 10.7.26.208 on the primary DNS, stopped nginx on Mac 2 and flushed the client cache; the client resolved 10.7.26.208 and got HTTP 200 from `edge2`. Both backend logs show requests from 10.7.26.208 (Mac 3 at 23:37:56 and 23:40:50, Mac 4 at 23:38:34 and 23:40:54), confirming the standby edge was proxying. The record and Mac 2's nginx were then restored.

## 4. Troubleshooting findings (Ext F)

See `docs/phase2/troubleshooting_ExtF.md` for the full table. Nine real faults were diagnosed layer by layer: DHCP IP changes, empty shell variables in new Terminal tabs, a pf syntax error from an empty variable, the macOS firewall blocking DNS, NXDOMAIN from 8.8.8.8 listed on clients, a ProtonVPN scoped resolver, a stale nginx process, backends blocked by the managed-Mac firewall, and a cutover record not applied on the backup DNS. Lesson: check the lowest layer first.

## 5. Single point of failure and limitations

The nginx edge on Mac 2 is the single point of failure in the Phase 1 design. Ext E reduces it with a standby edge and DNS cutover, but the cutover is manual and clients may keep the old IP for up to 30 s.

- Faster failover: two edges sharing a floating IP with VRRP (keepalived), or DNS health checks.
- DNS consistency: during the cutover only the primary was updated; had it failed, the backup would have sent clients to the old edge. Zone transfer would keep both in sync.
- Mac 1 carries two roles (primary DNS + standby edge).
- Backend health checks are passive; an active check would detect failures before users do.
- Tests used `curl -k`; a trusted local CA on all clients would remove certificate warnings.

## 6. Evidence index

| Ext | File (evidence/phase2/) | Captured on | Shows |
|---|---|---|---|
| A | `A-backup-dns/A_backup_dig.txt` | Mac 4 | Backup DNS answers 10.7.7.183 |
| A | `A-backup-dns/A_baseline_dig.txt` | Mac 2 | Answer from 10.7.26.208 |
| A | `A-backup-dns/A_failover_dig.txt` | Mac 2 | Primary down, answer from 10.7.2.69 |
| B | `B-ttl/B_ttl_before.txt` | Mac 2 | TTL 30, 10.7.7.183 |
| B | `B-ttl/B_cached_old.txt`, `B_dig_new.txt`, `B_after_ttl.txt` | Mac 2 | New record 10.7.11.228 |
| C | `C-firewall/C_pf_rules_A.txt`, `C_pf_rules_B.txt` | Mac 3, Mac 4 | Loaded pf rules |
| C | `C-firewall/C_blocked_A.txt`, `C_blocked_B.txt` | Mac 1 | Direct access timed out |
| C | `C-firewall/C_allowed_A.txt`, `C_allowed_B.txt` | Mac 2 | Edge allowed |
| D | `D-failover/D_both.txt`, `D_only_B.txt`, `D_resumed.txt`, `D_502.txt` | Mac 2 | Failover sequence |
| E | `E-cutover/E_before.txt`, `E_cached.txt`, `E_after.txt` | Mac 2 | edge1 → edge2 |
| All | `terminal-logs/` | All | Full command history |

## 7. Configuration bundle

Final configs are committed per Mac under each `MacN .../phase2/` folder: `dnsmasq.conf` (Mac 1, Mac 4), `nginx.conf` (Mac 2), `nginx-standby-edge2.conf` (Mac 1), `pf.cn.conf` + rollback (Mac 3, Mac 4), `backend.py` (Mac 3, Mac 4).
