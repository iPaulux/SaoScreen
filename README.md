# SaoScreen

X (Twitter) bot in Python 3 -> [@SAO_Screenshots](https://x.com/SAO_Screenshots)

Posts a screenshot of SAO every 30 minutes, in order, and updates the bio with the current episode.
It can also answer mentions containing `#mysaocharacter` with a random character.

Uses the **X API v2** (`POST /2/tweets`, `POST /2/media/upload`, `GET /2/users/:id/mentions`).

## Setup

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env   # then fill in your keys
```

In the [X developer portal](https://developer.x.com/en/portal/dashboard), set the app permissions to
**Read and write**, then regenerate the Access Token and Secret.

Screenshots go in `screen/ep<N>/<i>.jpg` (`ep1/0.jpg`, `ep1/1.jpg`, ...), generated with `screen/cut.py`.
They are not in the repo.

## Usage

```bash
.venv/bin/python saoscreen.py status          # where the bot is at
.venv/bin/python saoscreen.py post --dry-run  # check without posting
.venv/bin/python saoscreen.py post            # post the next screenshot
.venv/bin/python saoscreen.py reply           # answer #mysaocharacter mentions
```

The position is stored in `variableS.txt` (season), `variableEP.txt` (episode), `variableE.txt`
(episode folder) and `variableI.txt` (screenshot index).

### Every 30 minutes (cron)

```cron
*/30 * * * * cd /path/to/SaoScreen && .venv/bin/python saoscreen.py post >> bot.log 2>&1
```

## Backends (`X_BACKEND` in `.env`)

- **`twikit`** (free): uses the `auth_token` and `ct0` cookies of the bot account, logged in on
  x.com (browser DevTools > Cookies). Not an official API: it is against X's automation rules,
  the account can be locked or suspended, and it can break when X changes its website.
  `reply` is disabled with this backend. Check with `saoscreen.py whoami`.
- **`api`** (official): X API v2, pay-per-use credits on developer.x.com (about $0.015 per post).
  Updating the bio uses a v1.1 endpoint that may be refused; the bot then only prints a warning.
