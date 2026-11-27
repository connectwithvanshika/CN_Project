# Ext F – Troubleshooting Runbook and Findings

Owner: Riya Garg · Team Lost Packets · Phase 2

## Layer-by-layer checklist (run from a client, in this order)

| Layer | Command | What it proves |
|---|---|---|
| 1 DNS | `dig app.team1.test` · `scutil --dns \| grep nameserver` | Right resolver, right IP, no NXDOMAIN |
| 2 IP | `ping -c3 10.7.7.183` | Host reachable on the LAN |
| 3 TCP | `nc -vz -w3 10.7.7.183 443` · `nc -vz -w3 10.7.11.228 3001` · `nc -vz -w3 10.7.2.69 3002` | Port open (refused = nothing listening, timeout = firewall) |
| 4 TLS | `openssl s_client -connect app.team1.test:443 -servername app.team1.test </dev/null` | Certificate matches the name |
| 5 HTTP | `curl -v https://app.team1.test/api/status` · Mac 2: `sudo nginx -t; tail -20 /opt/homebrew/var/log/nginx/error.log` | Edge and backends answer |

## Faults we hit during Phase 2 (real incidents)

| # | Symptom | Layer | Root cause | Fix |
|---|---|---|---|---|
| 1 | `dig @Mac1` timed out; IPs differed from Phase 1 | IP | DHCP gave new leases; one Mac briefly on another subnet (10.3.x) | Checked `ipconfig getifaddr en0` on every Mac, one shared `export` line, same Wi-Fi |
| 2 | `couldn't get address for ''`, `No host part in the URL`, `sed: -i may not be used with stdin` | Config | New Terminal tab = empty shell variables | Re-paste setup block in every tab; `echo $M1 $M2 $M3 $M4` first |
| 3 | `pf.cn.conf:29: syntax error`, rules not loaded (Mac 3 and Mac 4) | Config / TCP | Rule became `from  to any port 300x` because `$M2` was empty | Rebuilt from backup with the IP written out; verified with `pfctl -sr` |
| 4 | dnsmasq listening (seen in `lsof`) but `dig` to LAN IP timed out | Transport | macOS application firewall blocked inbound UDP 53 | Allowed dnsmasq in the firewall |
| 5 | `NXDOMAIN` from `SERVER: 8.8.8.8` | DNS | Client listed 8.8.8.8; public DNS doesn't know our private zone and NXDOMAIN is final | Clients list only our two servers; dnsmasq forwards other names to 8.8.8.8 |
| 6 | Extra 8.8.8.8 resolver on Mac 2 | DNS | Scoped resolver from ProtonVPN | Verified harmless with `dscacheutil -q host -a name app.team1.test` |
| 7 | `nginx -s reload`: invalid PID; `bind() address already in use` | App | Stale nginx process without PID file | `sudo pkill nginx`, `lsof -iTCP:443`, start fresh |
| 8 | All requests via edge → 502 | TCP / App | Backends not running; managed-Mac firewall set `node` to Block (locked) | Ran backends with Python `http.server` (allowed); verified with `nc`/`curl` from Mac 2 |
| 9 | Cutover record change not applied on Mac 4 | DNS | `sed` ran with empty `$DNSCONF` | Primary still answered; lesson: update and `grep` every DNS server |

**Lesson:** start at the lowest layer. Most "app" failures were really a changed IP, a blank variable, or a firewall.

## Practice faults for the live evaluation
- Stop dnsmasq on Mac 1 (and Mac 4) → DNS layer fails.
- Wrong IP in `host-record` → resolves but connects to the wrong host.
- Stop a backend → nginx fails over; stop both → 502.
- Wrong upstream port in nginx (`3009`) → `error.log` shows connection refused.
- `sudo pfctl -f /etc/pf.cn.conf -e` on a backend → direct access times out.
