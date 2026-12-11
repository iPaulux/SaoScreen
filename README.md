# SaoScreen

X (Twitter) bot that posts the whole Sword Art Online anime, one screenshot every 30 minutes,
in order → [@Sao_Screenshots](https://x.com/Sao_Screenshots)

The profile bio follows the episode currently being posted.

## How it works

- Screenshots live in `screen/ep<N>/<i>.jpg` or `.png` (one folder per episode, one frame
  every ~5 seconds, about 250 per episode). They are not in the repo (14 GB).
- Each run of `saoscreen.py post` posts the next screenshot, then moves the position forward.
  After the last folder it starts over at `ep1/0`.
- Before posting, each screenshot is checked and **skipped** (never deleted) when it is:
  - **corrupt**: the file can't be decoded;
  - **black**, **white** or **flat**: nothing can be seen, and no small detail stands out
    (a title card like "SAO will return" on black is kept);
  - a **duplicate**: about 99.6 % identical to the last posted screenshot (still shots).
- The bio is updated when the episode changes, and retried at the next post if X refused it.

### Seasons

| Season | Folders | Bio | Approx. time at 48 posts/day |
|---|---|---|---|
| Season 1 | `ep1`–`ep25` | Saison 1 - Ep N | 125 days |
| Season 2 | `ep26`–`ep49` | Saison 2 - Ep N | 120 days |
| Alicization | `ep50`–`ep96` | Saison Alicization - Ep N | 240 days |
| Ordinal Scale | `ep97` | Ordinal Scale - Extra Movie | 25 days |
| ~~Gun Gale Online~~ | `ep98`–`ep109` | *not posted* (`SKIPPED_SEASONS`) | – |
| Progressive | `ep110` | Progressive - Aria of a Starless Night | 23 days |

The table is `SEASONS` in `saoscreen.py`. To post Gun Gale Online again, empty `SKIPPED_SEASONS`.

## Repository

| Path | What |
|---|---|
| `saoscreen.py` | the bot |
| `requirements.txt` | Python dependencies |
| `.env.example` | credentials template, copy it to `.env` |
| `caracter/` | character pictures for the `#mysaocharacter` replies |
| `tools/cut_screens.py` | extract screenshots from a video file |
| `deploy/` | systemd service + timer used on the server |

Files the bot writes next to itself (not in git): `variableE.txt` / `variableI.txt`
(current folder and screenshot), `variableS.txt` / `variableEP.txt` (season and episode,
for reference), `last_posted.txt`, `last_bio.txt`, `last_seen_id.txt`.

## Connecting to X (`X_BACKEND` in `.env`)

- **`twikit`** (free, used in production): posts through the web session of the bot account,
  with its `auth_token` and `ct0` cookies (x.com, logged in, browser DevTools > Cookies).
  Not an official API: it is against X's automation rules, the account can be locked, and it
  can break when X changes its website. Logging out of that browser session invalidates the
  cookies. `reply` is disabled with this backend.
- **`api`**: official X API v2 with OAuth 1.0a keys. Pay-per-use credits on developer.x.com
  (about $0.015 per post).

Check the connection without posting: `python saoscreen.py whoami`.

## Commands

```bash
python saoscreen.py status          # current position, next screenshot, bio
python saoscreen.py post --dry-run  # which screenshot would be posted (and which are skipped)
python saoscreen.py post            # post the next screenshot
python saoscreen.py whoami          # check the credentials
python saoscreen.py reply           # answer #mysaocharacter mentions (api backend only)
```

## Server setup (Ubuntu, systemd)

```bash
apt-get install -y python3-venv git
useradd --system --home-dir /opt/saoscreen --shell /usr/sbin/nologin saoscreen
git clone https://github.com/iPaulux/SaoScreen.git /opt/saoscreen
cd /opt/saoscreen
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env && chmod 600 .env   # then fill it in
# copy the screenshots into /opt/saoscreen/screen/
chown -R saoscreen:saoscreen /opt/saoscreen
cp deploy/saoscreen.service deploy/saoscreen.timer /etc/systemd/system/
systemctl daemon-reload && systemctl enable --now saoscreen.timer
```

The timer runs `saoscreen.py post` at :00 and :30, with up to 3 minutes of random delay.

### Day to day

```bash
systemctl list-timers saoscreen.timer        # next post
journalctl -u saoscreen -f                   # logs
systemctl start saoscreen.service            # post one screenshot now (follows the queue)
systemctl disable --now saoscreen.timer      # stop posting
```

Update: `cd /opt/saoscreen && sudo -u saoscreen git pull && sudo -u saoscreen .venv/bin/pip install -r requirements.txt`

Restart from the beginning: delete `variableI.txt` and `variableE.txt`.

When the twikit cookies expire, the logs show an authentication error: copy fresh
`auth_token` / `ct0` values into `.env`.
