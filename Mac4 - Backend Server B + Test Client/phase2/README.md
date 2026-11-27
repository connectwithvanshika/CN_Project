# Mac 4 – Phase 2 (Krish Garg)

IP: `10.7.2.69` · Roles: Backend B on port 3002, backup DNS, test client

## Ext A – backup DNS
```bash
brew install dnsmasq
sudo cp dnsmasq.conf /opt/homebrew/etc/dnsmasq.conf
sudo brew services restart dnsmasq
dig @10.7.2.69 app.team1.test +short        # 10.7.7.183
```
When Riya stopped the primary (22:47:59), Mac 2's lookup was answered by `SERVER: 10.7.2.69` with the same IP.
Upstream changed from `1.1.1.1` to `8.8.8.8` after clients lost internet name resolution.

## Backend B
```bash
python3 backend.py B 3002        # keep this Terminal open
```
Backend log confirms Ext D (23:21:52: six requests in a row while A was down) and Ext E
(requests from the standby edge 10.7.26.208 at 23:38:34 and 23:40:54).

## Ext C – pf isolation (port 3002, only Mac 2 allowed)
```bash
sudo cp /etc/pf.conf /etc/pf.conf.bak
sudo cp pf.cn.conf /etc/pf.cn.conf
sudo pfctl -f /etc/pf.cn.conf -e
sudo pfctl -sr | tail -3
# rollback
sudo pfctl -f /etc/pf.conf && sudo pfctl -d
```

## Issues hit on this Mac
- First dnsmasq config written with blank values (new Terminal tab, empty variables) → `dig: couldn't get address for ''`. Rewrote with real IPs.
- First pf load: `/etc/pf.cn.conf:29: syntax error` (empty `$M2`). Fixed by writing the IP literally.
- Ext E record flip did not apply here (`sed` with empty `$DNSCONF`). Primary answered so the cutover held; lesson: update and verify both DNS servers.
