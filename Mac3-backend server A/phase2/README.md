# Mac 3 – Phase 2 (Nitanshu Goyal)

IP: `10.7.11.228` · Role: Backend A on port 3001

## Backend
```bash
python3 backend.py A 3001        # keep this Terminal open
curl http://localhost:3001/api/status
```
Why Python: this Mac is college-managed. `socketfilterfw --listapps` showed
`/opt/homebrew/Cellar/node@22/.../node  (Block incoming connections)` and the
setting could not be changed (GUI arrows disabled, CLI says "managed Mac").
Python was already allowed, so the backend was rewritten with `http.server`.

## Ext C – pf isolation (port 3001, only Mac 2 allowed)
```bash
sudo cp /etc/pf.conf /etc/pf.conf.bak          # rollback copy (stock file)
sudo cp pf.cn.conf /etc/pf.cn.conf             # stock rules + 3 Phase 2 rules
sudo pfctl -f /etc/pf.cn.conf -e
sudo pfctl -sr | tail -3
# pass quick on lo0 all flags S/SA keep state
# pass in quick inet proto tcp from 10.7.7.183 to any port = 3001 flags S/SA keep state
# block drop in quick proto tcp from any to any port = 3001
```

### Rollback
```bash
sudo pfctl -f /etc/pf.conf && sudo pfctl -d    # -> "pf disabled"
sudo pfctl -s info | head -1                   # Status: Disabled
```

## Ext D – my part
Stopped Backend A (Ctrl+C) → nginx sent all traffic to B; restarted → sharing resumed.

## Issues hit on this Mac
- First pf load failed: `/etc/pf.cn.conf:29: syntax error` because `$M2` was empty in a new tab (`from  to any port 3001`). Fixed by writing the IP literally.
- `400 Bad request` lines in the backend log = someone opened `https://` on port 3001 (plain HTTP). Harmless.
