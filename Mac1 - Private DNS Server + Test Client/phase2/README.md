# Mac 1 – Phase 2 (Riya Garg)

IP: `10.7.26.208` · Roles: primary DNS, test client, standby edge `edge2`

## What changed in Phase 2
- `dnsmasq.conf`: records now use `host-record` with **TTL 30 s**; upstream `server=8.8.8.8` so clients only need our two DNS servers.
- Clients point to primary then backup: `sudo networksetup -setdnsservers Wi-Fi 10.7.26.208 10.7.2.69`.
- `nginx-standby-edge2.conf`: second nginx edge for Ext E (same certificate as Mac 2, header `X-Edge: edge2`).

## Ext A – backup DNS failover (my part)
```bash
sudo brew services stop dnsmasq      # primary down -> Mac 2 tests, answer comes from 10.7.2.69
sudo brew services start dnsmasq     # restore
```

## Ext B – controlled record change (my part)
```bash
sed -i '' "s/app.team1.test,10.7.7.183,30/app.team1.test,10.7.11.228,30/" /opt/homebrew/etc/dnsmasq.conf
sudo brew services restart dnsmasq
# revert
sed -i '' "s/app.team1.test,10.7.11.228,30/app.team1.test,10.7.7.183,30/" /opt/homebrew/etc/dnsmasq.conf
sudo brew services restart dnsmasq
```

## Ext C – isolation test from a non-edge client (my part)
```bash
curl -m 3 http://10.7.11.228:3001/api/status   # timed out with pf on
curl -m 3 http://10.7.2.69:3002/api/status     # timed out with pf on
curl -sk https://app.team1.test/api/status     # still worked through the edge
```

## Ext E – standby edge + DNS cutover (my part)
```bash
sudo nginx -t && sudo nginx
curl -skI --resolve app.team1.test:443:127.0.0.1 https://app.team1.test/api/status   # HTTP/2 200, x-edge: edge2
sed -i '' "s/app.team1.test,10.7.7.183,30/app.team1.test,10.7.26.208,30/" /opt/homebrew/etc/dnsmasq.conf
sudo brew services restart dnsmasq      # cutover; revert the same way afterwards
```

## Issues hit on this Mac
- dnsmasq was listening on `10.7.x:53` but other Macs timed out → allowed dnsmasq in the macOS application firewall.
- DHCP changed my IP twice; always check `ipconfig getifaddr en0` first.
