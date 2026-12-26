"""Read-only Instagram snapshots. Never print API payloads, URLs or tokens."""
import json
import os
import subprocess
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from publish import IG_USER_ID, EXPECTED_USERNAME

ROOT = "https://graph.facebook.com/v27.0/"
CERT = Path(__file__).with_name("insights-public.pem")


class Failure(Exception):
    pass


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def get(path, **params):
    token = os.environ.get("IG_ACCESS_TOKEN", "").strip()
    if not token:
        raise Failure("missing IG_ACCESS_TOKEN")
    req = urllib.request.Request(ROOT + path + "?" + urllib.parse.urlencode(params),
                                 headers={"Authorization": "Bearer " + token})
    try:
        with urllib.request.build_opener(NoRedirect).open(req, timeout=20) as resp:
            return json.load(resp)
    except urllib.error.HTTPError as exc:
        try:
            code = int(json.load(exc)["error"]["code"])
        except (ValueError, TypeError, KeyError):
            code = -1
        raise Failure(f"HTTP {exc.code} Meta {code}") from None


def metrics(mid, names, read):
    try:
        result = read(mid + "/insights", metric=",".join(names))
    except Failure as exc:
        if len(names) > 1 and str(exc).endswith("Meta 100"):
            combined = {}
            for key in names:
                combined.update(metrics(mid, [key], read))
            return combined
        if str(exc).endswith(("Meta 190", "Meta 4", "Meta 17", "Meta 613")):
            raise
        return {key: str(exc) for key in names}
    values = {}
    for item in result["data"]:
        entries = item.get("values") or [item.get("total_value", {})]
        value = entries[-1].get("value")
        if isinstance(value, (int, float)):
            values[item["name"]] = value
    return {key: values.get(key) for key in names}


def collect(now, scheduled, read=get):
    account = read(IG_USER_ID, fields="username")
    if account.get("username") != EXPECTED_USERNAME:
        raise Failure("unexpected Instagram account")
    items = read(IG_USER_ID + "/media", limit=25,
                 fields="id,media_type,media_product_type,permalink,timestamp,caption,like_count,comments_count")
    rows = []
    for item in items["data"]:
        age = (now - datetime.fromisoformat(item["timestamp"])).total_seconds() / 3600
        window = next((h for h in (24, 168) if h <= age < h + 3), None)
        if scheduled and not window:
            continue
        mid = item["id"]
        if not mid.isdigit():
            raise Failure("invalid media ID")
        row = {k: item.get(k) for k in ("permalink", "timestamp", "media_type",
                                       "media_product_type", "like_count", "comments_count")}
        row.update(title=(item.get("caption") or "")[:120], age_hours=round(age, 3),
                   window_hours=window)
        row.update(metrics(mid, ["views", "reach", "saved", "shares"], read))
        # Unsupported or inaccessible metrics remain unknown, not zero.
        if any(isinstance(row[k], (int, float)) for k in ("reach", "views", "saved", "shares")):
            row.update(metrics(mid, ["follows"], read))
            if item.get("media_product_type") == "REELS":
                row.update(metrics(mid, ["ig_reels_avg_watch_time"], read))
        rows.append(row)
    if not scheduled and not rows:
        raise Failure("empty media list")
    return {"observed_at": now.isoformat(), "posts": rows}


def encrypt(snapshot, destination):
    subprocess.run(["openssl", "cms", "-encrypt", "-binary", "-aes-256-gcm",
                    "-outform", "DER", "-out", str(destination), str(CERT)],
                   input=json.dumps(snapshot, ensure_ascii=False).encode(), check=True,
                   env={"PATH": os.environ["PATH"]})


def diagnostic():
    # Never emit a raw error message or the list of granted scopes.
    try:
        permissions = get("me/permissions")["data"]
        granted = {p["permission"] for p in permissions if p.get("status") == "granted"}
        return "instagram_manage_insights " + ("granted" if "instagram_manage_insights" in granted else "not listed")
    except Exception:
        return "permission list unavailable"


def main():
    snapshot = collect(datetime.now(timezone.utc), os.getenv("EVENT") == "schedule")
    rows = snapshot["posts"]
    if rows:
        encrypt(snapshot, "insights.cms")
        if not any(isinstance(row.get("reach"), (int, float)) for row in rows):
            reason = next((row["reach"] for row in rows if isinstance(row["reach"], str)), "no data")
            raise Failure("reach unavailable: " + reason + " / " + diagnostic())
        for name in ("views", "reach", "saved", "shares", "follows", "ig_reels_avg_watch_time"):
            available = any(isinstance(row.get(name), (int, float)) for row in rows)
            print("::notice::" + name + (" available" if available else " unavailable"))


if __name__ == "__main__":
    try:
        main()
    except Failure as exc:
        print("::error::" + str(exc))
        raise SystemExit(1) from None
    except Exception as exc:
        raise SystemExit("Collection failed: " + type(exc).__name__) from None
