"""SAO Screenshots bot for X (ex-Twitter).

Two backends, picked with X_BACKEND in .env:
    api     official X API v2 (needs paid credits)
    twikit  logged-in web session cookies, free but against X's automation rules

Usage:
    python saoscreen.py post      # post the next screenshot (run every 30 min via cron)
    python saoscreen.py reply     # answer mentions containing #mysaocharacter (api only)
    python saoscreen.py status    # show the current position, without posting
    python saoscreen.py whoami    # check the credentials, without posting

Credentials are read from a .env file next to this script (see .env.example).
"""

import argparse
import asyncio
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

IMAGE_EXTS = (".jpg", ".png")

# Which screen/ep<e> folders belong to each season, and how the bio names it.
# (season, first folder, last folder, label; {ep} = episode number inside the season)
SEASONS = [
    (1, 1, 25, "Saison 1 - Ep {ep}"),
    (2, 26, 49, "Saison 2 - Ep {ep}"),
    (3, 50, 96, "Saison Alicization - Ep {ep}"),
    (4, 97, 97, "Ordinal Scale - Extra Movie"),
    (5, 98, 109, "SAO Alternative: Gun Gale Online - Ep {ep}"),
    (6, 110, 110, "Progressive - Aria of a Starless Night"),
]
LAST_FOLDER = SEASONS[-1][2]


# --------------------------------------------------------------------------- #
# X API
# --------------------------------------------------------------------------- #

def load_credentials(keys):
    load_dotenv(BASE_DIR / ".env")
    creds = {k: os.getenv(k) for k in keys}
    missing = [k for k, v in creds.items() if not v]
    if missing:
        sys.exit(f"Missing credentials in .env: {', '.join(missing)}")
    return creds


def make_bot():
    load_dotenv(BASE_DIR / ".env")
    backend = (os.getenv("X_BACKEND") or "api").strip().lower()
    if backend == "twikit":
        return TwikitBot()
    if backend == "api":
        return XBot()
    sys.exit(f"Unknown X_BACKEND '{backend}' (use 'api' or 'twikit')")


class XBot:
    """Official X API v2 (OAuth 1.0a user context)."""

    name = "api"

    def __init__(self):
        c = load_credentials(
            ("X_API_KEY", "X_API_SECRET", "X_ACCESS_TOKEN", "X_ACCESS_TOKEN_SECRET")
        )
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

    def whoami(self):
        me = self.client.get_me().data
        return me.username, me.id


class _TransactionIdGenerator:
    """Stand-in for twikit's X-Client-Transaction-Id generator.

    twikit 2.3.3 (unmaintained) can't parse X's current pages anymore
    ("Couldn't get KEY_BYTE indices"). XClientTransaction is the maintained library it
    was copied from. It must read the logged-in home page: logged-out visitors get a
    new site that has none of the data it needs.
    """

    def __init__(self, cookies):
        import bs4
        from x_client_transaction import ClientTransaction
        from x_client_transaction.utils import (
            generate_headers, get_ondemand_file_url, handle_x_migration,
        )

        session = requests.Session()
        session.headers = generate_headers()
        for name, value in cookies.items():
            session.cookies.set(name, value, domain=".x.com")
        home = handle_x_migration(session)
        ondemand = session.get(get_ondemand_file_url(response=home), timeout=30)
        self._ct = ClientTransaction(
            home_page_response=home,
            ondemand_file_response=bs4.BeautifulSoup(ondemand.content, "html.parser"),
        )
        self.home_page_response = home  # twikit only checks that this is set

    def generate_transaction_id(self, method, path):
        return self._ct.generate_transaction_id(method=method, path=path)


class TwikitBot:
    """X web session through twikit, using the auth_token and ct0 browser cookies.

    Same methods as XBot. Not an official API: it can break when X changes its site,
    and X may lock or suspend accounts automated this way.
    """

    name = "twikit"
    PROFILE_URL = "https://x.com/i/api/1.1/account/update_profile.json"

    def __init__(self):
        import twikit  # only needed for this backend

        c = load_credentials(("X_AUTH_TOKEN", "X_CT0"))
        cookies = {"auth_token": c["X_AUTH_TOKEN"], "ct0": c["X_CT0"]}
        self.client = twikit.Client("en-US")
        self.client.set_cookies(cookies)
        self.client.client_transaction = _TransactionIdGenerator(cookies)
        self.loop = asyncio.new_event_loop()

    def _run(self, coro):
        return self.loop.run_until_complete(coro)

    def tweet(self, text=None, image=None, reply_to=None):
        # Calls twikit's raw GraphQL request instead of Client.create_tweet: that one
        # posts, then crashes while parsing the author (X dropped fields twikit expects),
        # which would make the bot post the same screenshot again next time.
        async def go():
            media_ids = [await self.client.upload_media(str(image))] if image else []
            media = [{"media_id": m, "tagged_users": []} for m in media_ids]
            response, _ = await self.client.gql.create_tweet(
                False, text or "", media, None, reply_to, None, None, False,
                None, None, None,
            )
            if response.get("errors"):
                raise RuntimeError(f"Could not tweet: {response['errors'][0]}")
            return response["data"]["create_tweet"]["tweet_results"]["result"]["rest_id"]
        return self._run(go())

    def update_bio(self, description):
        # twikit has no helper for this: call the endpoint the website itself uses.
        async def go():
            # pylint: disable=protected-access
            headers = dict(self.client._base_headers)
            headers["content-type"] = "application/x-www-form-urlencoded"
            await self.client.post(
                self.PROFILE_URL, data={"description": description}, headers=headers
            )
        try:
            self._run(go())
        except Exception as exc:  # pylint: disable=broad-except
            print(f"Warning: could not update bio ({exc})")

    def whoami(self):
        # Raw settings request: twikit's User parsing breaks on X's current data.
        settings, _ = self._run(self.client.v11.settings())
        return settings["screen_name"], "-"


# --------------------------------------------------------------------------- #
# State (kept in the original variable*.txt files)
# --------------------------------------------------------------------------- #

def read_int(name):
    return int((BASE_DIR / name).read_text().strip())


def write_int(name, value):
    (BASE_DIR / name).write_text(str(value))


def season_of(e):
    """(season, episode inside the season, bio label) for screen folder ep<e>."""
    for season, first, last, label in SEASONS:
        if first <= e <= last:
            ep = e - first + 1
            return season, ep, label.format(ep=ep)
    sys.exit(f"Folder ep{e} is not in SEASONS")


def load_state():
    # variableEP/variableS are derived from e, they are only written for reference.
    return {
        "i": read_int("variableI.txt"),  # screenshot number inside the episode folder
        "e": read_int("variableE.txt"),  # episode folder (screen/ep<e>)
    }


def save_state(st):
    season, ep, _ = season_of(st["e"])
    write_int("variableI.txt", st["i"])
    write_int("variableE.txt", st["e"])
    write_int("variableEP.txt", ep)
    write_int("variableS.txt", season)


def folder_images(e):
    """{number: path} of the screenshots in screen/ep<e>, .jpg or .png."""
    folder = SCREEN_DIR / f"ep{e}"
    if not folder.is_dir():
        return {}
    return {
        int(f.stem): f for f in folder.iterdir()
        if f.suffix.lower() in IMAGE_EXTS and f.stem.isdigit()
    }


def current_image(st):
    """Path of the screenshot to post: number i, or the next one if i is missing."""
    images = folder_images(st["e"])
    following = sorted(n for n in images if n >= st["i"])
    return images[following[0]] if following else None


def next_state(st):
    """Next screenshot. Missing numbers are skipped (ep2 has no 121); after the
    last image of a folder, go to the next folder; after the last one, start over."""
    images = folder_images(st["e"])
    following = sorted(n for n in images if n > st["i"])
    if following:
        return {"i": following[0], "e": st["e"]}
    e = st["e"] + 1
    return {"i": 0, "e": e if e <= LAST_FOLDER else 1}


def bio_for(st):
    return f"{BIO_PREFIX}{season_of(st['e'])[2]} {BIO_SUFFIX}"


# --------------------------------------------------------------------------- #
# Commands
# --------------------------------------------------------------------------- #

def cmd_post(args):
    st = load_state()
    path = current_image(st)
    if path is None:
        sys.exit(f"No screenshot from number {st['i']} in {SCREEN_DIR / f'ep{st["e"]}'}")
    st["i"] = int(path.stem)
    season, ep, _ = season_of(st["e"])

    print(f"Posting {path.relative_to(BASE_DIR)} (S{season} E{ep})")
    if args.dry_run:
        return

    bot = make_bot()
    tweet_id = bot.tweet(image=path)
    print(f"Posted tweet {tweet_id}")

    # Bio only changes with the episode: avoid an extra API call every 30 min.
    if st["i"] == 0 or args.bio:
        bot.update_bio(bio_for(st))

    save_state(next_state(st))


def cmd_reply(args):
    bot = make_bot()
    if bot.name != "api":
        sys.exit("reply only works with X_BACKEND=api (kept off with twikit to limit risk)")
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
    season, ep, _ = season_of(st["e"])
    path = current_image(st)
    print(f"Season {season} - Ep {ep} (folder ep{st['e']}, image {st['i']})")
    print(f"Next file: {path or 'MISSING'}")
    print(f"Bio: {bio_for(st)} ({len(bio_for(st))}/160 chars)")


def cmd_whoami(_args):
    bot = make_bot()
    username, user_id = bot.whoami()
    print(f"Backend {bot.name}: connected as @{username} ({user_id})")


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
    sub.add_parser("whoami", help="check the credentials").set_defaults(func=cmd_whoami)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
