# Mac 2 – Phase 2 (Vanshika Yadav)

IP: `10.7.7.183` · Roles: main nginx edge `edge1` (TLS + load balancer), main test client

## What changed in Phase 2
- Upstream: `max_fails=1 fail_timeout=5s` (was 2 / 10s), retry also on `http_503`, `proxy_connect_timeout 2s`.
- `add_header X-Edge edge1` so the client can see which edge answered.
- Backend IPs updated to the new DHCP leases (10.7.11.228, 10.7.2.69).

## Ext D – backend failover test
```bash
for i in 1 2 3 4 5 6; do curl -sk https://app.team1.test/api/status; echo; done
```
| Step | Result |
|---|---|
| Both backends up (23:20:58) | B, B, A, B, A, B |
| Backend A stopped (23:21:52) | 6 × B, no errors |
| Backend A restarted (23:22:18) | B, B, A, B, A, B |
| Both stopped | HTTP 502 |

**Single point of failure:** this nginx. If Mac 2 stops, both backends are healthy but unreachable. Ext E (standby edge on Mac 1 + DNS cutover) mitigates it; VRRP/keepalived with a floating IP would remove it.

## Ext E – cutover test (client side)
```bash
curl -skI https://app.team1.test/api/status | grep -i x-edge      # edge1
# Riya flips app.team1.test -> 10.7.26.208
sudo nginx -s stop                                                  # main edge down
sudo dscacheutil -flushcache; sudo killall -HUP mDNSResponder
curl -skI https://app.team1.test/api/status | grep -iE 'HTTP|x-edge' # HTTP/2 200, edge2
sudo nginx                                                          # restore after revert
```

## Issues hit on this Mac
- `nginx -s reload` → invalid PID; `bind() address already in use` → stale nginx; fixed with `sudo pkill nginx` then `sudo nginx`.
- Extra 8.8.8.8 resolver from ProtonVPN — harmless, verified with `dscacheutil`.
