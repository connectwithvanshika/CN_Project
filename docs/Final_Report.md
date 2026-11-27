# Lost Packets: A Resilient Private Network Service on Four Macs

**Computer Networks Project (CSAI321): Final Report (Phase 1 and Phase 2)**

| | |
|---|---|
| Team | Lost Packets (Team 1) |
| Members | Riya Garg (Mac 1), Vanshika Yadav (Mac 2), Nitanshu Goyal (Mac 3), Krish Garg (Mac 4) |
| Network | College LAN `10.7.0.0/19`, gateway `10.7.0.1` |
| Service | `https://app.team1.test` |
| Phase 2 demonstration | 26 November 2026 |
| Repository | This repository (`CN_Project`) |

---

## Abstract

This project builds a small private web service on four Mac laptops that share one college LAN, and then hardens it. In **Phase 1** the team built the service layer by layer: a private DNS server, two identical backend servers, an nginx reverse proxy that balances load between them, HTTPS using a team-made certificate authority, HTTP caching, and a Wireshark packet analysis. Five faults were injected and diagnosed to show how each layer fails.

Phase 1 had a weakness: every component existed exactly once. **Phase 2** gives every hop a backup or a guard: a second DNS server, a short DNS TTL so changes spread quickly, a firewall that lets only the edge reach the backends, faster nginx failover between backends, and a standby edge that clients are moved to by a DNS change. Each extension was demonstrated live and backed by command output stored in the repository. The team also diagnosed nine real faults, which produced a bottom-up troubleshooting method.

---

## Contents

1. Introduction and objectives
2. Network design and roles
3. Phase 1: Building the service
4. Phase 2: Resilience and isolation
5. Troubleshooting (Extension F)
6. Results summary
7. Limitations and future work
8. Conclusion
9. Individual contributions
10. Evidence index and repository map
11. Glossary

---

## 1. Introduction and Objectives

A web service reached by name involves several cooperating layers. A client first asks **DNS** for an IP address, opens a **TCP** connection, negotiates **TLS** for encryption, and sends an **HTTP** request, which an edge server forwards to one of several **backends**. A failure in any layer makes the service appear broken, and the symptom often points at the wrong layer.

The objectives were:

1. Build the full chain (DNS, edge, backends, TLS) on a real LAN using four physical machines.
2. Observe the behaviour of each protocol with standard tools (`dig`, `curl`, `nc`, `openssl`, Wireshark).
3. Remove single points of failure and add isolation (Phase 2).
4. Learn to diagnose faults from the bottom layer upward.

The design maps directly to cloud components, which keeps the project realistic:

| Our component | Cloud equivalent |
|---|---|
| dnsmasq on Mac 1 (and Mac 4) | Route 53 private hosted zone |
| nginx on Mac 2 | Application Load Balancer / CDN edge |
| Backends on Mac 3 and Mac 4 | Instances in a target group |
| `pf` rules on the backends | Security groups |
| Standby edge + DNS cutover | Multi-AZ failover |

---

## 2. Network Design and Roles

All four Macs are on one subnet (`10.7.0.0/19`, mask `255.255.224.0`, gateway `10.7.0.1`, interface `en0`). The IP addresses are assigned by DHCP and changed between the two phases.

| Mac | Owner | Phase 1 IP | Phase 2 IP (final) | Phase 2 role |
|---|---|---|---|---|
| Mac 1 | Riya Garg | `10.7.19.168` | `10.7.26.208` | Primary DNS (dnsmasq), test client, standby edge `edge2` |
| Mac 2 | Vanshika Yadav | `10.7.14.3` | `10.7.7.183` | Main edge `edge1`: nginx, TLS, load balancer, main test client |
| Mac 3 | Nitanshu Goyal | `10.7.6.33` | `10.7.11.228` | Backend A on port 3001 |
| Mac 4 | Krish Garg | `10.7.20.243` | `10.7.2.69` | Backend B on port 3002, backup DNS (dnsmasq) |

### Final topology (Phase 2)

```text
Client ──DNS (UDP 53)──> Mac 1 primary dnsmasq ──(if down)──> Mac 4 backup dnsmasq
   │                         └─ other names forwarded to 8.8.8.8
   │  app.team1.test = 10.7.7.183 (TTL 30 s)
   └──HTTPS (TCP 443)──> Mac 2 nginx edge1 ──HTTP──> Mac 3 Backend A :3001
                               │                 └──> Mac 4 Backend B :3002
          (DNS cutover) ──> Mac 1 nginx edge2 ── same two backends
```

The client never learns a backend address. It only talks to a DNS server and to the edge. This is what lets backends be added, moved or fail without any change on the client.

---

## 3. Phase 1: Building the Service

The platform was built one layer at a time, and each layer was verified with a network tool before the next was added. A failure could therefore always be traced to a single layer.

| # | Layer | Mac | Verification |
|---|---|---|---|
| 1 | LAN | all | `ping` between every pair of Macs |
| 2 | DNS | 1 | `dig app.<team>.test` returns Mac 2's IP from Mac 1 |
| 3 | Backends | 3, 4 | `curl` shows `X-Backend: A` / `B` |
| 4 | Load balancer | 2 | repeated `curl` alternates A, B, A, B |
| 5 | TLS | 2 | `curl -v https://…` shows TLS 1.3 and the team CA as issuer, without `-k` |
| 6 | Caching | 3, 4 | conditional `curl` returns `304 Not Modified` |
| 7 | Packet capture | 3 | Wireshark `.pcapng` of one full request |

### 3.1 Network inventory

Every Mac recorded its IP address, subnet mask, gateway, interface and MAC address, and reachability between all machines was proved with `ping`. Screenshots are in `01_Network_Inventory/` and in each Mac's folder. Details: `docs/01-architecture.md`.

### 3.2 Private DNS (Mac 1)

dnsmasq on Mac 1 answers the project names itself (`app` and `api` map to Mac 2's IP), returns `NXDOMAIN` for any other name in the private zone, and forwards ordinary names such as `google.com` to an upstream resolver so internet access keeps working. Every Mac points its DNS setting at Mac 1.

Key directives: `listen-address` and `bind-interfaces` (serve only the intended interfaces), `no-resolv` (avoid a lookup loop), `server=` (upstream), `local=/zone/` (authoritative zone, never forwarded) and `host-record=` (the A record). A `dig` showing `SERVER: <Mac 1 IP>#53` proves the answer came from our own server. Details: `docs/03-private-dns.md`.

### 3.3 Backend servers (Mac 3 and Mac 4)

A dependency-free Python REST server was run twice: as Backend A on port 3001 (Mac 3) and as Backend B on port 3002 (Mac 4). Every response carries an `X-Backend` header, so a client can see which instance answered. Endpoints:

| Request | Result | Purpose |
|---|---|---|
| `GET /` | 200, "Backend X is running" | Required by the brief |
| `GET /api/status` | 200, JSON with time, `Cache-Control: no-store` | Dynamic, never cached |
| `GET /api/info` | 200 with `ETag` and `max-age=60`, or `304` on a matching `If-None-Match` | Caching demonstration |

The server binds to `0.0.0.0` rather than `127.0.0.1`. The loopback address accepts connections from the same machine only, so nginx on Mac 2 would have received *connection refused*. Details: `docs/04-backend-services.md`.

### 3.3a Reverse proxy and load balancing (Mac 2)

nginx on Mac 2 is the single entry point. An `upstream` block lists the two backends; the default **round-robin** policy sends requests alternately to A and B. If a backend refuses a connection or times out, `proxy_next_upstream` retries the same request on the other one, so the client does not see the failure. The balancer was first verified over plain HTTP, and A/B alternation was confirmed before TLS was added. Details: `docs/05-nginx-reverse-proxy-load-balancing.md`.

### 3.4 HTTPS and TLS

Mac 2 created a team certificate authority (RSA 4096) and used it to sign a server certificate for `app` and `api` with Subject Alternative Names. The CA certificate was imported into every Mac's System keychain, so clients accept the connection without warnings and without `curl -k`. nginx terminates TLS (versions 1.2 and 1.3) and forwards plain HTTP to the backends.

A client checks three things: the certificate is signed by a trusted CA, the hostname appears in the SAN list, and the certificate is within its validity period. The private keys never leave Mac 2. Details: `docs/06-https-tls.md`.

### 3.5 HTTP caching

`/api/info` is cacheable for 60 seconds and identified by an ETag (a hash of the body). Within 60 seconds the browser sends no request at all (fresh hit). After that it sends `If-None-Match` and receives a headers-only `304 Not Modified`. `/api/status` is `no-store` and always fetched in full. Both backends run the *same file*, so they produce the *same ETag*; otherwise a conditional request handled by the other backend would return a full `200`. Details: `docs/07-http-caching.md`.

### 3.6 Packet capture

Mac 3 captured its Wi-Fi traffic in Wireshark while requesting the HTTPS URL. Because Mac 3 is both a client and Backend A, every stage crosses its interface:

| Stage | Observation |
|---|---|
| DNS | UDP query from an ephemeral port to Mac 1 on port 53; response holds Mac 2's IP |
| TCP handshake | SYN, SYN-ACK, ACK to Mac 2 |
| TLS handshake | ClientHello with SNI, ServerHello, Certificate (issuer = team CA), key exchange, ChangeCipherSpec |
| Encrypted data | "Application Data" records: the HTTP request is not readable |
| TLS termination | Between Mac 2 and Mac 3 on port 3001 the request is **readable plain HTTP** |

TLS 1.2 was forced for the capture because TLS 1.3 encrypts the Certificate message. The capture also illustrates sockets (IP plus port), ephemeral versus well-known ports, and TCP sequence/acknowledgement numbers. Details: `docs/08-packet-capture.md`.

### 3.7 Failure demonstrations

Five faults were injected and each was diagnosed with the same order of checks: DNS, then TCP, then TLS, then HTTP.

| # | Fault | Observation | Failed layer |
|---|---|---|---|
| F1 | Client uses the wrong DNS server | Lookup returns `NXDOMAIN`, but `ping` by IP works | DNS |
| F2 | DNS record points to the wrong IP | Lookup succeeds, connection fails | DNS answer, then TCP |
| F3 | One backend stopped | All requests return 200 from the other backend | none (masked by the edge) |
| F4 | Both backends stopped | DNS, TCP and TLS succeed; nginx returns `502` | upstream of the edge |
| F5 | Wrong destination port | Host reachable, port refuses | Transport |

The lesson: DNS and IP connectivity are independent, DNS is a directory rather than a connection, and an IP identifies a host while the port identifies a service. Details: `docs/09-failure-demos.md`.

### 3.8 Weakness found in Phase 1

Every component existed once: one DNS server, one edge, and a backend path with no protection from direct access. Phase 2 addresses exactly this.

---

## 4. Phase 2: Resilience and Isolation

Principle: **every part of the service gets a backup or a guard.**

| Ext | Goal | Mechanism |
|---|---|---|
| A | DNS survives the loss of one server | Second dnsmasq on Mac 4 with identical records |
| B | Changes spread quickly | TTL 30 s on every record |
| C | Backends reachable only through the edge | `pf` firewall rules on Mac 3 and Mac 4 |
| D | Loss of one backend is invisible to clients | Tuned nginx failover |
| E | Loss of the edge is survivable | Standby nginx on Mac 1, reached by a DNS change |
| F | Faults can be found quickly | Layer-by-layer troubleshooting method |

### 4.0 What changed from Phase 1

| Area | Phase 1 | Phase 2 |
|---|---|---|
| DNS | One dnsmasq server on Mac 1 | Primary on Mac 1 and backup on Mac 4; clients list both |
| DNS records | Static | `host-record` with TTL 30 s |
| DNS upstream | Clients pointed at Mac 1 | `server=8.8.8.8` inside dnsmasq; clients list only our two servers (never 8.8.8.8) |
| nginx upstream | `max_fails=2 fail_timeout=10s` | `max_fails=1 fail_timeout=5s`, retry also on `http_503`, `proxy_connect_timeout 2s` |
| Edge identity | none | `X-Edge: edge1` on Mac 2, `edge2` on the standby |
| Standby edge | none | nginx on Mac 1 with the same configuration and certificate |
| Backends | Original backend program (`server.py` in the Phase 1 docs) | Python `http.server` (`backend.py`) on the same ports, with the same endpoints |
| Firewall | off | `pf` rules on both backends, then rolled back |

**Note on the backend runtime.** The lab Macs are college-managed. Their application firewall set `node` to "Block incoming connections", and the setting is locked (the GUI controls are disabled and the command line reports "managed Mac"). Other Macs therefore could not reach a Node backend. Python was already allowed, so the backends were rewritten with Python's `http.server`, keeping the same `/api/status` endpoint and `X-Backend` header.

### 4.1 Ext A: Backup DNS

A second dnsmasq on Mac 4 serves exactly the same `host-record` entries as the primary on Mac 1. Every client lists both resolvers:

```bash
sudo networksetup -setdnsservers Wi-Fi 10.7.26.208 10.7.2.69
```

The resolver asks the first server and, if it does not reply within the timeout, asks the second. The client needs no change.

| Time (IST) | Test (from Mac 2) | Result |
|---|---|---|
| 22:47:19 | Baseline `dig app.team1.test` | `SERVER: 10.7.26.208`, answer `10.7.7.183`, TTL 30 |
| 22:47:59 | Primary dnsmasq stopped, same query | `SERVER: 10.7.2.69`, same answer |

*DNS failure versus application failure.* When DNS fails the name does not resolve at all. When the application fails the name resolves, but the TCP connection is refused or nginx returns 502.

*Why 8.8.8.8 was removed from clients.* A public resolver answers `NXDOMAIN` for our private zone, and NXDOMAIN is a final answer, so our own servers were never asked. dnsmasq now forwards non-local names to 8.8.8.8 itself.

### 4.2 Ext B: TTL and a controlled record change

Both records carry a 30-second TTL, visible in the `dig` answer. The record for `app.team1.test` was changed on the primary to `10.7.11.228` and then reverted. New queries returned the new IP from both `dig` and the system resolver cache.

The test did **not** capture a stale cached answer: the previous lookup was older than 30 s, so the cache had already expired. A client that resolved less than 30 s before the change keeps the old IP until the TTL expires or the cache is flushed:

```bash
sudo dscacheutil -flushcache; sudo killall -HUP mDNSResponder
```

`dig` can show the new IP while an application shows the old one, because `dig` asks the server directly whereas applications use the operating system cache (mDNSResponder). A short TTL is what makes a planned cutover converge quickly; lowering the TTL *before* a migration lets old answers expire sooner.

### 4.3 Ext C: Service isolation with pf

Without a firewall, any Mac could connect straight to a backend (`10.7.11.228:3001`) and bypass nginx. Each backend now loads `/etc/pf.cn.conf`: the stock macOS rules plus three rules.

```text
pass quick on lo0 all                                              # the Mac can still reach itself
pass in quick proto tcp from 10.7.7.183 to any port 3001           # only the edge (Mac 2) is let in
block in quick proto tcp from any to any port 3001                 # everyone else is dropped
```

(Mac 4 uses port 3002.) `quick` means the first matching rule decides, so the allow rule must come before the block rule.

```bash
sudo cp /etc/pf.conf /etc/pf.conf.bak           # backup for rollback
sudo cp pf.cn.conf /etc/pf.cn.conf
sudo pfctl -f /etc/pf.cn.conf -e                # load rules and enable pf
sudo pfctl -sr | tail -3                        # verify the three rules
sudo pfctl -f /etc/pf.conf && sudo pfctl -d     # rollback
```

| Time (IST) | From | Target | Result |
|---|---|---|---|
| 23:30 | Mac 1 | Backend directly (both ports) | Timed out after 3006 ms |
| 23:30:28 | Mac 1 | Through the edge | JSON from Backend A |
| 23:30:55 | Mac 2 (the edge) | Backend directly | JSON from A and B |
| 23:31:47 | Mac 1 | Backend directly, after rollback | JSON from A and B |

The edge still works because its source IP is the allowed one, and clients only ever talk to the edge on port 443. A blocked connection *times out* rather than being *refused*, because the firewall drops the packet silently.

*Fault met while doing this.* The first load failed with `pf.cn.conf:29: syntax error`. The edge IP was held in a shell variable (`$M2`) that was empty in a freshly opened Terminal tab, so the rule read `from  to any port 3001`. The fix was to write the IP literally and verify with `pfctl -sr`.

### 4.4 Ext D: Backend failover

nginx detects failure *passively*. After one failed connection (`max_fails=1`) a backend is skipped for 5 seconds (`fail_timeout=5s`), and `proxy_next_upstream error timeout http_502 http_503` retries the request on the other backend. `proxy_connect_timeout 2s` bounds the wait when a whole machine is offline.

```nginx
upstream backends {
    server 10.7.11.228:3001 max_fails=1 fail_timeout=5s;   # Backend A (Mac 3)
    server 10.7.2.69:3002   max_fails=1 fail_timeout=5s;   # Backend B (Mac 4)
}
```

Six requests were sent through nginx in each state:

| State | Time (IST) | Backend A | Backend B | Client errors |
|---|---|---|---|---|
| Both up | 23:20:58 | 2 | 4 | 0 |
| A stopped | 23:21:52 | 0 | 6 | 0 |
| A restarted | 23:22:18 | 2 | 4 | 0 |
| Both stopped | about 23:23 | 0 | 0 | `502 Bad Gateway` |

The logs on Mac 3 and Mac 4 show the same pattern at the same timestamps. With both backends down, nginx itself is healthy but has nothing to forward to, hence *Bad Gateway*. The weak point that remains is the edge itself, which Ext E addresses.

### 4.5 Ext E: Standby edge and DNS cutover

A second nginx instance on Mac 1 uses the same configuration and the **same certificate** as Mac 2 and adds the header `X-Edge: edge2`. The same certificate matters because the client checks that the certificate matches `app.team1.test`; a different one would fail TLS.

Procedure: start the standby, confirm it works, change the A record for `app.team1.test` to `10.7.26.208` on the primary DNS, stop nginx on Mac 2, flush the client cache and request the service.

| Step | Time (IST) | Result |
|---|---|---|
| Standby tested with `--resolve` to Mac 1 | about 23:38 | `HTTP/2 200`, `x-edge: edge2` |
| Before cutover | about 23:39 | `x-edge: edge1` |
| After cutover, Mac 2 nginx stopped | about 23:40 | DNS returns `10.7.26.208`, `HTTP/2 200`, `x-edge: edge2` |
| Restored | about 23:41 | `x-edge: edge1` |

As independent proof, both backend logs show requests arriving from `10.7.26.208` (Mac 1): Mac 3 at 23:37:56 and 23:40:50, Mac 4 at 23:38:34 and 23:40:54.

*Risk found.* Only the primary DNS received the change. Had it failed, the backup would have sent clients to the dead edge. Updating and checking every DNS server is part of the procedure.

---

## 5. Troubleshooting (Extension F)

### 5.1 Method

Start at the lowest layer and move up; the first failing check names the faulty layer.

| Layer | Command | What it proves |
|---|---|---|
| 1 DNS | `dig app.team1.test`, `scutil --dns \| grep nameserver` | Right resolver, right IP, no NXDOMAIN |
| 2 IP | `ping -c3 10.7.7.183` | Host reachable on the LAN |
| 3 TCP | `nc -vz -w3 10.7.7.183 443` | Port open |
| 4 TLS | `openssl s_client -connect app.team1.test:443 -servername app.team1.test` | Certificate matches the name |
| 5 HTTP | `curl -v https://app.team1.test/api/status`, nginx `error.log` | Edge and backends answer |

**Refused versus timed out.** *Connection refused* means the host is reachable but nothing is listening on that port. *Timed out* means packets are being dropped (usually a firewall) or the host is gone.

### 5.2 Real faults met during Phase 2

| # | Symptom | Layer | Root cause | Fix |
|---|---|---|---|---|
| 1 | `dig @Mac1` timed out; IPs differed from Phase 1 | IP | DHCP gave new leases; one Mac briefly on another subnet | Checked `ipconfig getifaddr en0` on every Mac; one shared IP list; same Wi-Fi |
| 2 | `couldn't get address for ''`, `No host part in the URL` | Config | New Terminal tab means empty shell variables | Re-paste the setup block in every tab; `echo $M1 $M2 $M3 $M4` first |
| 3 | `pf.cn.conf:29: syntax error` (Mac 3 and Mac 4) | Config / TCP | Rule became `from  to any port 300x` (empty variable) | Rebuilt from backup with the IP written out; verified with `pfctl -sr` |
| 4 | dnsmasq listening but `dig` to the LAN IP timed out | Transport | macOS application firewall blocked inbound UDP 53 | Allowed dnsmasq in the firewall |
| 5 | `NXDOMAIN` from `SERVER: 8.8.8.8` | DNS | Client listed 8.8.8.8, which does not know our private zone | Clients list only our two servers; dnsmasq forwards other names |
| 6 | Extra 8.8.8.8 resolver on Mac 2 | DNS | Scoped resolver from a VPN | Verified harmless with `dscacheutil -q host -a name app.team1.test` |
| 7 | `nginx -s reload`: invalid PID; `bind() address already in use` | App | Stale nginx process without a PID file | `sudo pkill nginx`, `lsof -iTCP:443`, start fresh |
| 8 | All requests via the edge returned 502 | TCP / App | Backends not running; managed-Mac firewall blocked `node` | Python `http.server` backends; verified with `nc` and `curl` from Mac 2 |
| 9 | Cutover record change not applied on Mac 4 | DNS | `sed` ran with an empty `$DNSCONF` | Primary still answered; lesson: update and `grep` every DNS server |

**Lesson.** Most errors that looked like application bugs were really a changed IP, a blank variable, or a firewall.

---

## 6. Results Summary

| Ext | Test | Result |
|---|---|---|
| A | Primary DNS stopped | Name still resolved, answered by `10.7.2.69` |
| B | Record changed to `10.7.11.228` | New IP returned; TTL 30 s visible |
| C | Direct access from a non-edge Mac with pf on | Timed out (3 s); through the edge: 200 OK; rollback verified |
| D | One backend stopped | 6 of 6 requests served by the other, 0 client errors |
| D | Both backends stopped | `502 Bad Gateway` |
| E | Edge stopped and DNS changed | Client received 200 from `edge2` |
| F | Nine real faults | Each diagnosed layer by layer and fixed |

All five extensions (A to E) worked live on 26 November 2026.

---

## 7. Limitations and Future Work

| Limitation | Improvement |
|---|---|
| The active edge is a single point of failure; the cutover is manual and clients may keep the old IP for up to 30 s | Two edges sharing a floating IP with VRRP (keepalived), or DNS health checks |
| During the cutover only the primary DNS was updated | DNS zone transfer so both servers stay in sync automatically |
| Mac 1 carries two roles (primary DNS and standby edge) | Dedicated standby machine |
| nginx health checks are passive: a failure is noticed only when a real request fails | Active health checks |
| Some tests used `curl -k` | Install the team CA on all clients so certificate checks are never skipped |
| `pf` rules were applied by hand | Configuration management (a script or Ansible) |

---

## 8. Conclusion

Phase 1 produced a working private service in which DNS, the edge, the backends and TLS each behaved as designed and could be observed with standard tools. Phase 2 showed that a service is only as reliable as its weakest hop, and gave every hop a backup or a guard: a second DNS server, a short TTL, a firewall that forces traffic through the edge, nginx failover that hides a lost backend, and a standby edge reachable by a DNS change. The nine real faults taught one durable habit: check the lowest layer first. The remaining single point of failure, the active edge, is understood and has a clear path to removal.

---

## 9. Individual Contributions

| Member | Machine and role | Contribution |
|---|---|---|
| Riya Garg | Mac 1: primary DNS, test client, standby edge | Rebuilt primary dnsmasq with TTL 30 and upstream forwarding; ran the DNS failover and record-change tests (Ext A, B); isolation test from a non-edge client (Ext C); set up standby nginx `edge2` and performed the DNS cutover (Ext E); fixed the local firewall blocking DNS; wrote the troubleshooting runbook (Ext F) |
| Vanshika Yadav | Mac 2: main edge, main test client | Tuned nginx failover (`max_fails`, `proxy_next_upstream`); added the `X-Edge` header; ran the Ext D failover and 502 tests; captured client evidence for A to E; supplied the configuration and certificate for the standby edge; diagnosed a stale nginx process; wrote the Phase 2 final report, contributions and evidence index |
| Nitanshu Goyal | Mac 3: Backend A | Diagnosed the managed-Mac firewall blocking `node`; replaced the backends with Python `http.server`; wrote, tested and rolled back the pf isolation rules (Ext C); stopped and restarted Backend A for Ext D; wrote the architecture document |
| Krish Garg | Mac 4: Backend B, backup DNS | Built the backup dnsmasq (Ext A) and mirrored record changes; ran Backend B; wrote and rolled back pf rules for port 3002 (Ext C); wrote the viva preparation and presentation |

All four members took part in the Ext F troubleshooting practice and the live demonstration.

---

## 10. Evidence Index and Repository Map

Evidence files are stored under `evidence/phase2/`.

| Ext | File | Captured on | Shows |
|---|---|---|---|
| A | `A-backup-dns/A_backup_dig.txt` | Mac 4 | Backup DNS answers `10.7.7.183` |
| A | `A-backup-dns/A_baseline_dig.txt` | Mac 2 | Answer from `10.7.26.208` |
| A | `A-backup-dns/A_failover_dig.txt` | Mac 2 | Primary down, answer from `10.7.2.69` |
| B | `B-ttl/B_ttl_before.txt` | Mac 2 | TTL 30, `10.7.7.183` |
| B | `B-ttl/B_cached_old.txt`, `B_dig_new.txt`, `B_after_ttl.txt` | Mac 2 | New record `10.7.11.228` |
| C | `C-firewall/C_pf_rules_B.txt` | Mac 4 | Loaded pf rules |
| C | `C-firewall/C_blocked_A.txt`, `C_blocked_B.txt` | Mac 1 | Direct access timed out |
| C | `C-firewall/C_allowed_A.txt`, `C_allowed_B.txt` | Mac 2 | Edge allowed |
| D | `D-failover/D_both.txt`, `D_only_B.txt`, `D_resumed.txt`, `D_502.txt` | Mac 2 | Failover sequence |
| E | `E-cutover/E_before.txt`, `E_cached.txt`, `E_after.txt` | Mac 2 | `edge1` to `edge2` |
| All | `terminal-logs/` | All | Full command history of each Mac |

Phase 1 screenshots are in the four `Mac N …` folders and in `01_Network_Inventory/`.

| Path | Contents |
|---|---|
| `README.md` | Overview, topology, quick start |
| `docs/01` to `docs/09` | Phase 1 documentation |
| `docs/phase2/` | Phase 2 architecture, contributions, troubleshooting, viva prep, presentation |
| `Mac1 … /phase2/` | `dnsmasq.conf`, `nginx-standby-edge2.conf` |
| `Mac2 … /phase2/` | `nginx.conf` (edge1) |
| `Mac3 … /phase2/` | `backend.py`, `pf.cn.conf` |
| `Mac4 … /phase2/` | `backend.py`, `dnsmasq.conf` (backup), `pf.cn.conf` |
| `evidence/phase2/` | Test outputs and terminal logs |

---

## 11. Glossary

| Term | Meaning |
|---|---|
| DNS | Translates names to IP addresses |
| TTL | Time to live: how long a client may cache a DNS answer |
| NXDOMAIN | "This name does not exist"; a final answer |
| Reverse proxy | A server that accepts client connections and forwards them to backends |
| Load balancer | Distributes requests across several backends |
| Round robin | Backends take turns in order |
| Upstream | The pool of backend servers behind nginx |
| TLS | Encrypts a connection and proves the server's identity |
| CA | Certificate authority: signs certificates that clients trust |
| SAN | Subject Alternative Name: hostnames a certificate is valid for |
| ETag / 304 | Content fingerprint / "your cached copy is still current" |
| pf | The packet filter (firewall) built into macOS |
| Failover | Automatic switch to a backup when a component fails |
| Single point of failure | A component whose loss stops the whole service |
| Ephemeral port | Temporary high-numbered port the OS gives a client connection |
| 502 Bad Gateway | The proxy is up but its backend is not answering |
