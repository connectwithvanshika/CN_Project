# Lost Packets

**Computer Networks Project (CSAI321)** · Team 1

A private network service built on four Macs connected over one college LAN. The service is reachable at `https://app.team1.test`. Phase 1 builds it; Phase 2 makes every hop resilient (backup or guard).

---

## Team

| Member | Machine | Role (Phase 1) | Added in Phase 2 |
|---|---|---|---|
| **Riya Garg** | Mac 1 | Private DNS server + test client | Primary DNS with TTL 30 s, standby edge `edge2`, DNS cutover |
| **Vanshika Yadav** | Mac 2 | Edge: nginx reverse proxy, TLS, load balancer | Faster failover tuning, `X-Edge` header, failover tests |
| **Nitanshu Goyal** | Mac 3 | Backend A (port 3001) | Python backend, pf isolation rules, troubleshooting |
| **Krish Garg** | Mac 4 | Backend B (port 3002) + test client | Backup DNS, pf rules on port 3002, viva prep, presentation |

## Network

| Item | Value |
|---|---|
| Network | College LAN `10.7.0.0/19` (mask `255.255.224.0`) |
| Gateway | `10.7.0.1` |
| Interface | `en0` (Wi-Fi) |
| Domain | `app.team1.test`, `api.team1.test` |

DHCP changed the IPs between phases:

| Mac | Phase 1 IP | Phase 2 IP (final) | Phase 2 role |
|---|---|---|---|
| Mac 1 | `10.7.19.168` | `10.7.26.208` | Primary DNS, standby edge `edge2`, test client |
| Mac 2 | `10.7.14.3` | `10.7.7.183` | Main edge `edge1` (nginx, TLS, load balancer) |
| Mac 3 | `10.7.6.33` | `10.7.11.228` | Backend A `:3001` |
| Mac 4 | `10.7.20.243` | `10.7.2.69` | Backend B `:3002`, backup DNS |

---

## Architecture (Phase 2)

```text
Client ──DNS (UDP 53)──> Mac 1 primary dnsmasq ──(if down)──> Mac 4 backup dnsmasq
   │                         └─ other names forwarded to 8.8.8.8
   │  app.team1.test = 10.7.7.183 (TTL 30 s)
   └──HTTPS (TCP 443)──> Mac 2 nginx edge1 ──HTTP──> Mac 3 Backend A :3001
                               │                 └──> Mac 4 Backend B :3002
          (DNS cutover) ──> Mac 1 nginx edge2 ── same two backends
```

1. **Resolve:** the client asks Mac 1 for the name; if Mac 1 is silent it asks Mac 4.
2. **Connect:** HTTPS to nginx on Mac 2 (the same certificate is installed on the standby edge).
3. **Forward:** nginx picks Backend A or B and retries on the other if one fails.
4. **Guard:** `pf` on Mac 3 and Mac 4 drops everyone except the edge.

The client never learns a backend address; only the DNS server and the edge are visible.

---

## Phase 1: Build the service

| Topic | What was done | Doc |
|---|---|---|
| Architecture and IP inventory | Roles, IPs, subnet, gateway, ping connectivity | [01](docs/01-architecture.md) |
| Setup flow | Order of setup across the four Macs | [02](docs/02-setup-flow.md) |
| Private DNS | dnsmasq on Mac 1 serving the private zone | [03](docs/03-private-dns.md) |
| Backend services | Two identical backends on Mac 3 and Mac 4 | [04](docs/04-backend-services.md) |
| Reverse proxy + load balancing | nginx on Mac 2 balancing across A and B | [05](docs/05-nginx-reverse-proxy-load-balancing.md) |
| HTTPS / TLS | Team CA, signed certificate, TLS terminated at nginx | [06](docs/06-https-tls.md) |
| HTTP caching | `max-age`, ETag, `304 Not Modified` | [07](docs/07-http-caching.md) |
| Packet capture | Wireshark traces of DNS, TCP, TLS, HTTP | [08](docs/08-packet-capture.md) |
| Failure demos | What happens when each component fails | [09](docs/09-failure-demos.md) |

Phase 1 screenshots are in the per-Mac folders and in `01_Network_Inventory/`.

## Phase 2: Resilience and isolation

Principle: *every part of the service gets a backup or a guard.* Weak point of Phase 1: each component existed once.

| Ext | Goal | Result |
|---|---|---|
| **A** | Backup DNS on Mac 4 with the same records | Primary stopped, same answer from `10.7.2.69` |
| **B** | TTL 30 s and a controlled record change | New IP seen by `dig` and the system cache |
| **C** | pf firewall: only the edge may reach the backends | Direct access from Mac 1 timed out; via edge returned 200 |
| **D** | nginx backend failover (`max_fails=1 fail_timeout=5s`) | A stopped: 6 of 6 requests served by B, 0 client errors; both stopped: 502 |
| **E** | Standby edge on Mac 1 + DNS cutover | Mac 2 stopped, clients got 200 from `edge2` |
| **F** | Layer-by-layer troubleshooting (DNS → IP → TCP → TLS → HTTP) | 9 real faults diagnosed and fixed |

All extensions were demonstrated live on 26 Nov 2026.

**Note on backends:** the lab Macs are college-managed and their locked application firewall blocked `node`, so the Phase 2 backends run on Python `http.server` with the same `/api/status` endpoint.

**Known limitations:** the active edge is still a single point of failure; the DNS cutover is manual and clients may keep the old IP for up to 30 s; backend health checks are passive. Future scope: VRRP/keepalived floating IP, DNS zone transfer, active health checks, a trusted local CA on all clients.

### Phase 2 documents

| File | Contents |
|---|---|
| [**Final submission report (Phase 1 + 2)**](docs/Final_Report.md) · [.docx](docs/Final_Report.docx) | Complete report for submission |
| [Final report](docs/phase2/Phase2_Final_Report.md) | Topology, changes, results table, evidence index |
| [Architecture](docs/phase2/architecture.md) | Updated topology and service table |
| [Troubleshooting (Ext F)](docs/phase2/troubleshooting_ExtF.md) | Runbook and real faults |
| [Contributions](docs/phase2/contributions.md) | Who did what |
| [Viva prep](docs/phase2/viva_prep.md) | Likely questions with short answers |
| [Presentation](docs/phase2/Phase2_Presentation.pptx) | Final slides |
| [Evidence](evidence/phase2/) | `dig`/`curl` outputs for A–E and terminal logs |

---

## Repository layout

```text
CN_Project/
├── 01_Network_Inventory/            Phase 1 topology and IP inventory images
├── Mac1 - Private DNS Server + Test Client/
│   └── phase2/                      dnsmasq.conf, nginx-standby-edge2.conf
├── Mac2 - Load Balancer/
│   └── phase2/                      nginx.conf (edge1)
├── Mac3-backend server A/
│   └── phase2/                      backend.py, pf.cn.conf
├── Mac4 - Backend Server B + Test Client/
│   └── phase2/                      backend.py, dnsmasq.conf (backup), pf.cn.conf
├── docs/                            Phase 1 docs (01–09) and docs/phase2/
└── evidence/phase2/                 Test outputs and terminal logs
```

## Quick start (Phase 2)

```bash
# Mac 3 (Backend A)                      # Mac 4 (Backend B)
python3 backend.py A 3001                python3 backend.py B 3002

# Client check
dig app.team1.test                                   # DNS
curl -k https://app.team1.test/api/status            # via edge; see X-Backend / X-Edge headers

# pf isolation on a backend (rollback: sudo pfctl -f /etc/pf.conf && sudo pfctl -d)
sudo pfctl -f /etc/pf.cn.conf -e
```

Troubleshoot bottom-up: `dig` → `ping` → `nc -vz host port` → `openssl s_client` → `curl -v` + nginx `error.log`.
