"""Auto-post a finished short to Instagram Reels and YouTube Shorts.

    python post.py output/runway.mp4 "caption text"

Every platform is optional: it posts only where its keys are set (in .env locally,
or as GitHub Actions secrets). No keys are ever stored in the repo.

Instagram (Graph API, needs a Business/Creator account linked to a Facebook Page):
  IG_USER_ID, IG_ACCESS_TOKEN, and PUBLIC_VIDEO_BASE (a public URL prefix where the mp4
  can be fetched, e.g. https://raw.githubusercontent.com/<user>/startup-toons/main/)
YouTube (Data API v3, OAuth client + refresh token with youtube.upload scope):
  YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN
"""
import json, os, sys, time, urllib.parse, urllib.request


def load_env():
    if os.path.exists(".env"):
        for line in open(".env", encoding="utf-8"):
            if "=" in line and not line.startswith("#"):
                k, v = line.strip().split("=", 1)
                os.environ.setdefault(k, v)


def http(url, data=None, headers=None, method=None):
    body = urllib.parse.urlencode(data).encode() if isinstance(data, dict) else data
    req = urllib.request.Request(url, data=body, headers=headers or {}, method=method)
    with urllib.request.urlopen(req) as r:
        return r.headers, r.read()


def post_instagram(path, caption):
    uid, tok, base = (os.getenv(k) for k in ("IG_USER_ID", "IG_ACCESS_TOKEN", "PUBLIC_VIDEO_BASE"))
    if not (uid and tok and base):
        print("instagram: skipped (no keys)"); return
    g = "https://graph.facebook.com/v21.0"
    video_url = base.rstrip("/") + "/" + path.replace("\\", "/")
    _, b = http(f"{g}/{uid}/media", {"media_type": "REELS", "video_url": video_url, "caption": caption, "access_token": tok})
    cid = json.loads(b)["id"]
    for _ in range(40):  # wait for Instagram to process the video
        _, b = http(f"{g}/{cid}?fields=status_code&access_token={tok}")
        if json.loads(b).get("status_code") == "FINISHED":
            break
        time.sleep(10)
    _, b = http(f"{g}/{uid}/media_publish", {"creation_id": cid, "access_token": tok})
    print("instagram: posted", json.loads(b)["id"])


def post_youtube(path, caption):
    cid, sec, ref = (os.getenv(k) for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN"))
    if not (cid and sec and ref):
        print("youtube: skipped (no keys)"); return
    _, b = http("https://oauth2.googleapis.com/token",
                {"client_id": cid, "client_secret": sec, "refresh_token": ref, "grant_type": "refresh_token"})
    token = json.loads(b)["access_token"]
    title = caption.split("\n")[0][:90] + " #shorts"
    meta = json.dumps({"snippet": {"title": title, "description": caption, "categoryId": "27"},
                       "status": {"privacyStatus": "public", "selfDeclaredMadeForKids": False}}).encode()
    h, _ = http("https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status", meta,
                {"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=UTF-8",
                 "X-Upload-Content-Type": "video/mp4"}, "POST")
    _, b = http(h["Location"], open(path, "rb").read(), {"Authorization": f"Bearer {token}", "Content-Type": "video/mp4"}, "PUT")
    print("youtube: posted https://youtube.com/shorts/" + json.loads(b)["id"])


if __name__ == "__main__":
    load_env()
    video, caption = sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "Startup word of the day"
    for fn in (post_instagram, post_youtube):
        try:
            fn(video, caption)
        except Exception as e:  # one platform failing must not stop the other
            print(fn.__name__, "failed:", e)
