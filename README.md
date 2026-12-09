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

## API tiers

- **Free**: posting screenshots works. Updating the bio uses a v1.1 endpoint that may be refused;
  the bot then only prints a warning and keeps posting.
- **Reading mentions** (`reply`) is not included in the Free tier: it needs a paid access level.
