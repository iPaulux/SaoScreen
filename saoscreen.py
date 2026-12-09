"""SAO Screenshots bot for X (ex-Twitter), using the X API v2.

Usage:
    python saoscreen.py post      # post the next screenshot (run every 30 min via cron)
    python saoscreen.py reply     # answer mentions containing #mysaocharacter
    python saoscreen.py status    # show the current position, without posting

Credentials are read from a .env file next to this script (see .env.example).
"""

import argparse
import mimetypes
import os
import random
import sys
from pathlib import Path

import requests
import tweepy
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
SCREEN_DIR = BASE_DIR / "screen"
CHARACTER_DIR = BASE_DIR / "caracter"
LAST_SEEN_FILE = BASE_DIR / "last_seen_id.txt"

MEDIA_UPLOAD_URL = "https://api.x.com/2/media/upload"
HASHTAG = "#mysaocharacter"

BIO_SUFFIX = "(Probably Spoil and NSFW) | Dev by @CallMePaulux"
BIO_PREFIX = "Screenshots of SAO anime every 30 minutes in order. Currently on : "

# Global episode index (e) at which each season ends -> (season before, season after)
SEASON_BREAKS = {
    (26, 1): 2,
    (50, 2): 3,
    (97, 3): 4,
    (98, 4): 5,
}


# --------------------------------------------------------------------------- #
# X API
# --------------------------------------------------------------------------- #

def load_credentials():
    load_dotenv(BASE_DIR / ".env")
    keys = ("X_API_KEY", "X_API_SECRET", "X_ACCESS_TOKEN", "X_ACCESS_TOKEN_SECRET")
    creds = {k: os.getenv(k) for k in keys}
    missing = [k for k, v in creds.items() if not v]
    if missing:
        sys.exit(f"Missing credentials in .env: {', '.join(missing)}")
    return creds


class XBot:
    def __init__(self):
        c = load_credentials()
        self.client = tweepy.Client(
            consumer_key=c["X_API_KEY"],
            consumer_secret=c["X_API_SECRET"],
            access_token=c["X_ACCESS_TOKEN"],
            access_token_secret=c["X_ACCESS_TOKEN_SECRET"],
        )
        self.oauth1 = tweepy.OAuth1UserHandler(
            c["X_API_KEY"], c["X_API_SECRET"],
            c["X_ACCESS_TOKEN"], c["X_ACCESS_TOKEN_SECRET"],
        )
        # v1.1 client, only used for the profile bio (no v2 equivalent).
        self.api_v1 = tweepy.API(self.oauth1)

    def upload_image(self, path):
        """Upload an image with the v2 media endpoint and return its media id.

        tweepy's API.media_upload still targets the v1.1 endpoint, which X shut down.
        """
        mime = mimetypes.guess_type(str(path))[0] or "image/jpeg"
        with open(path, "rb") as f:
            resp = requests.post(
                MEDIA_UPLOAD_URL,
                auth=self.oauth1.apply_auth(),
                files={"media": (Path(path).name, f, mime)},
                data={"media_category": "tweet_image"},
                timeout=60,
            )
        if not resp.ok:
            raise RuntimeError(f"Media upload failed ({resp.status_code}): {resp.text}")
        return resp.json()["data"]["id"]

    def tweet(self, text=None, image=None, reply_to=None):
        media_ids = [self.upload_image(image)] if image else None
        resp = self.client.create_tweet(
            text=text, media_ids=media_ids, in_reply_to_tweet_id=reply_to
        )
        return resp.data["id"]

    def update_bio(self, description):
        try:
            self.api_v1.update_profile(description=description)
        except tweepy.TweepyException as exc:
            # Profile update is a v1.1 endpoint that some API tiers don't include.
            print(f"Warning: could not update bio ({exc})")


# --------------------------------------------------------------------------- #
# State (kept in the original variable*.txt files)
# --------------------------------------------------------------------------- #

def read_int(name):
    return int((BASE_DIR / name).read_text().strip())


def write_int(name, value):
    (BASE_DIR / name).write_text(str(value))


def load_state():
    return {
        "i": read_int("variableI.txt"),    # screenshot index inside the episode folder
        "e": read_int("variableE.txt"),    # global episode folder (screen/ep<e>)
        "ep": read_int("variableEP.txt"),  # episode number inside the season
        "s": read_int("variableS.txt"),    # season
    }


def save_state(st):
    write_int("variableI.txt", st["i"])
    write_int("variableE.txt", st["e"])
    write_int("variableEP.txt", st["ep"])
    write_int("variableS.txt", st["s"])


def screen_path(e, i):
    return SCREEN_DIR / f"ep{e}" / f"{i}.jpg"


def next_state(st):
    st = dict(st)
    if screen_path(st["e"], st["i"] + 1).is_file():
        st["i"] += 1
    else:
        st["i"] = 0
        st["e"] += 1
        st["ep"] += 1
    new_season = SEASON_BREAKS.get((st["e"], st["s"]))
    if new_season:
        st["s"] = new_season
        st["ep"] = 1
    return st


def bio_for(st):
    s, ep = st["s"], st["ep"]
    if s == 3:
        current = f"Saison Alicization - Ep {ep}"
    elif s == 4:
        current = "Ordinal Scale - Extra Movie"
    elif s == 5:
        current = "Progressive - Aria of a Starless Night"
    else:
        current = f"Saison {s} - Ep {ep}"
    return f"{BIO_PREFIX}{current} {BIO_SUFFIX}"


# --------------------------------------------------------------------------- #
# Commands
# --------------------------------------------------------------------------- #

def cmd_post(args):
    st = load_state()
    path = screen_path(st["e"], st["i"])
    if not path.is_file():
        sys.exit(f"Screenshot not found: {path}")

    print(f"Posting {path.relative_to(BASE_DIR)} (S{st['s']} E{st['ep']})")
    if args.dry_run:
        return

    bot = XBot()
    tweet_id = bot.tweet(image=path)
    print(f"Posted tweet {tweet_id}")

    # Bio only changes with the episode: avoid an extra API call every 30 min.
    if st["i"] == 0 or args.bio:
        bot.update_bio(bio_for(st))

    save_state(next_state(st))


def cmd_reply(args):
    bot = XBot()
    me = bot.client.get_me().data
    since_id = LAST_SEEN_FILE.read_text().strip() if LAST_SEEN_FILE.is_file() else None

    resp = bot.client.get_users_mentions(
        me.id, since_id=since_id or None, max_results=100
    )
    mentions = resp.data or []
    print(f"{len(mentions)} new mention(s)")

    for mention in sorted(mentions, key=lambda t: int(t.id)):
        print(f"{mention.id} - {mention.text}")
        if HASHTAG in mention.text.lower():
            image = random.choice(sorted(CHARACTER_DIR.glob("*.png")))
            name = "".join(c for c in image.stem if not c.isdigit())
            print(f"Replying with {name}")
            if not args.dry_run:
                bot.tweet(text=f"Your SAO character is {name} !",
                          image=image, reply_to=mention.id)
        if not args.dry_run:
            LAST_SEEN_FILE.write_text(str(mention.id))


def cmd_status(_args):
    st = load_state()
    path = screen_path(st["e"], st["i"])
    print(f"Season {st['s']} - Ep {st['ep']} (folder ep{st['e']}, image {st['i']})")
    print(f"Next file: {path} {'(OK)' if path.is_file() else '(MISSING)'}")
    print(f"Bio: {bio_for(st)}")


def main():
    parser = argparse.ArgumentParser(description="SAO Screenshots X bot")
    sub = parser.add_subparsers(dest="command", required=True)

    p_post = sub.add_parser("post", help="post the next screenshot")
    p_post.add_argument("--dry-run", action="store_true", help="don't call the API")
    p_post.add_argument("--bio", action="store_true", help="force a bio update")
    p_post.set_defaults(func=cmd_post)

    p_reply = sub.add_parser("reply", help=f"answer mentions with {HASHTAG}")
    p_reply.add_argument("--dry-run", action="store_true", help="don't reply")
    p_reply.set_defaults(func=cmd_reply)

    sub.add_parser("status", help="show the current position").set_defaults(func=cmd_status)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
