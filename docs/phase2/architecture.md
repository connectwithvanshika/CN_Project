# Phase 2 Architecture (Updated)

Owner: Nitanshu Goyal · Team Lost Packets

## Topology

```text
                         ┌────────────────────────────────────────────┐
                         │      College LAN 10.7.0.0/19 (Wi-Fi en0)    │
                         │             gateway 10.7.0.1                │
                         └────────────────────────────────────────────┘
  ┌─────────────────────────┐   ┌─────────────────────────┐
  │ Mac 1  10.7.26.208      │   │ Mac 2  10.7.7.183       │
  │ Riya                    │   │ Vanshika                │
  │ dnsmasq PRIMARY  :53    │   │ nginx edge1  :443/:80   │
  │ nginx edge2 (standby)   │   │ TLS + load balancer     │
  │ test client             │   │ main test client        │
  └─────────────────────────┘   └─────────────────────────┘
  ┌─────────────────────────┐   ┌─────────────────────────┐
  │ Mac 3  10.7.11.228      │   │ Mac 4  10.7.2.69        │
  │ Nitanshu                │   │ Krish                   │
  │ Backend A  :3001        │   │ Backend B  :3002        │
  │ pf: allow only Mac 2    │   │ dnsmasq BACKUP  :53     │
  │                         │   │ pf: allow only Mac 2    │
  └─────────────────────────┘   └─────────────────────────┘
```

## Service table

| Service | Host | Port / proto | Config |
|---|---|---|---|
| Primary DNS | Mac 1 | 53/UDP+TCP | `Mac1 .../phase2/dnsmasq.conf` |
| Backup DNS | Mac 4 | 53/UDP+TCP | `Mac4 .../phase2/dnsmasq.conf` |
| Edge edge1 | Mac 2 | 443/TCP (TLS), 80 → 301 | `Mac2 .../phase2/nginx.conf` |
| Edge edge2 (standby) | Mac 1 | 443/TCP (TLS) | `Mac1 .../phase2/nginx-standby-edge2.conf` |
| Backend A | Mac 3 | 3001/TCP (HTTP) | `Mac3 .../phase2/backend.py` |
| Backend B | Mac 4 | 3002/TCP (HTTP) | `Mac4 .../phase2/backend.py` |

Records: `app.team1.test` and `api.team1.test` → 10.7.7.183, TTL 30 s.

## Request flow (normal)

1. Client resolves `app.team1.test` → asks 10.7.26.208 (UDP 53); if no reply, asks 10.7.2.69.
2. Answer 10.7.7.183 (cached up to 30 s by mDNSResponder).
3. Client opens TCP 443 to Mac 2 → TLS handshake with the `app.team1.test` certificate.
4. nginx forwards HTTP to Backend A or B (round-robin); on error/timeout/502/503 it retries the other.
5. Backend returns JSON with `backend` name; nginx adds `X-Edge: edge1`.

## Failure flows

| Failure | What happens | Extension |
|---|---|---|
| Primary DNS down | Client falls back to backup DNS on Mac 4 | A |
| Record changed | Clients converge within 30 s or after cache flush | B |
| Direct access to backend | Dropped by pf unless source is 10.7.7.183 | C |
| One backend down | nginx marks it failed for 5 s, serves from the other | D |
| Both backends down | nginx returns 502 | D |
| Edge (Mac 2) down | DNS cut over to Mac 1, `edge2` serves | E |

Single point of failure: the edge on Mac 2 (mitigated by Ext E; removable with VRRP floating IP).
