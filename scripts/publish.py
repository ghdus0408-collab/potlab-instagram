"""승인된 카드뉴스(JPG 2~20장)나 릴스(MP4 1개)를 @potlab_korea에 게시한다.

MODE=check   : 계정, 이미지, 캡션을 점검하고 게시 준비까지만 한다 (게시 안 함)
MODE=publish : CONFIRM 값이 '승인'일 때만 실제로 게시한다
"""
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

API = os.environ.get("IG_API_BASE", "https://graph.facebook.com/v27.0")
POLL_SECONDS = float(os.environ.get("POLL_SECONDS", "60"))
EXPECTED_USERNAME = "potlab_korea"
# Meta 앱 대시보드(통합 로그인)에 표시되는 인스타그램 계정 ID
IG_USER_ID = "17841420421744867"


def stop(message):
    print(f"::error::{message}")
    sys.exit(1)


def call(method, path, token, **params):
    data = urllib.parse.urlencode(params)
    url = f"{API}/{path}"
    body = None
    if method == "GET":
        url += f"?{data}" if data else ""
    else:
        body = data.encode()
    request = urllib.request.Request(
        url, data=body, method=method, headers={"Authorization": f"Bearer {token}"}
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", "replace")[:500]
        stop(f"인스타그램이 요청을 거절했어요 ({error.code}): {detail}")
    except (urllib.error.URLError, TimeoutError) as error:
        stop(f"인스타그램에 연결하지 못했어요: {error}")


def wait_until_ready(container, token):
    # Meta 권장: 1분 간격으로 최대 5분 확인
    for attempt in range(6):
        status = call("GET", container, token, fields="status_code").get("status_code")
        if status == "FINISHED":
            return
        if status in ("ERROR", "EXPIRED"):
            stop(f"미디어 처리에 실패했어요 (상태: {status})")
        if attempt < 5:
            time.sleep(POLL_SECONDS)
    stop("5분 안에 미디어 처리가 끝나지 않았어요. 잠시 뒤 다시 실행해 주세요.")


def main():
    post_id = os.environ.get("POST_ID", "").strip()
    mode = os.environ.get("MODE", "check")
    token = os.environ.get("IG_ACCESS_TOKEN", "").strip()

    if not re.fullmatch(r"[A-Za-z0-9_-]+", post_id):
        stop("게시물 ID가 올바르지 않아요. 예: PL-20261225-v2")
    if mode not in ("check", "publish"):
        stop("mode는 check 또는 publish여야 해요.")
    if mode == "publish" and os.environ.get("CONFIRM", "").strip() != "승인":
        stop("실제 게시하려면 confirm 칸에 '승인'이라고 적어 주세요.")
    if not token:
        stop("IG_ACCESS_TOKEN이 없어요. GitHub Secrets에 등록해 주세요.")

    folder = Path("posts") / post_id
    record = folder / "published.json"
    if record.exists():
        stop(f"이미 게시한 게시물이에요: {record.read_text(encoding='utf-8')}")
    cover = folder / "cover.jpg"
    images = sorted(p for p in folder.glob("*.jpg") if p != cover)
    videos = sorted(folder.glob("*.mp4"))
    if videos and (len(videos) > 1 or images):
        stop("릴스 폴더에는 MP4 1개와 cover.jpg만 넣어 주세요.")
    if videos and not cover.exists():
        stop("cover.jpg가 없어요. 프로필에서 제목이 잘리지 않게 커버를 넣어 주세요.")
    if not videos and not 2 <= len(images) <= 20:
        stop(f"JPG 이미지가 2~20장이어야 해요. 지금은 {len(images)}장이에요.")
    caption_file = folder / "caption.txt"
    if not caption_file.exists():
        stop("caption.txt가 없어요.")
    caption = caption_file.read_text(encoding="utf-8").strip()
    if not caption or len(caption) > 2200:
        stop(f"캡션은 1~2,200자여야 해요. 지금은 {len(caption)}자예요.")

    account = call("GET", IG_USER_ID, token, fields="id,username")
    if account.get("username") != EXPECTED_USERNAME:
        stop(f"연결된 계정이 @{account.get('username')}예요. 게시를 중단했어요.")
    user_id = IG_USER_ID
    print(f"계정 확인: @{EXPECTED_USERNAME}")

    # 기록 저장 전에 실행이 끊긴 경우의 중복 게시 방지
    recent = call("GET", f"{user_id}/media", token, fields="caption,permalink", limit="25")
    for media in recent.get("data", []):
        if (media.get("caption") or "").strip() == caption:
            stop(f"같은 캡션의 게시물이 이미 있어요: {media.get('permalink')}")

    base = (
        f"https://raw.githubusercontent.com/{os.environ['GITHUB_REPOSITORY']}"
        f"/{os.environ['GITHUB_SHA']}/posts/{post_id}/"
    )
    if videos:
        container = call(
            "POST", f"{user_id}/media", token, media_type="REELS",
            video_url=base + urllib.parse.quote(videos[0].name),
            cover_url=base + cover.name, caption=caption, share_to_feed="true",
        )
        wait_until_ready(container["id"], token)
        print(f"릴스 준비: {videos[0].name}")
    else:
        # 먼저 모두 요청한 뒤 확인해서 대기 시간을 줄인다
        children = []
        for image in images:
            item = call(
                "POST", f"{user_id}/media", token,
                image_url=base + urllib.parse.quote(image.name), is_carousel_item="true",
            )
            children.append(item["id"])
        for image, child in zip(images, children):
            wait_until_ready(child, token)
            print(f"이미지 준비: {image.name}")
        container = call(
            "POST", f"{user_id}/media", token,
            media_type="CAROUSEL", children=",".join(children), caption=caption,
        )
        wait_until_ready(container["id"], token)

    if mode == "check":
        print("점검 통과: 게시하지 않았어요. 이제 publish로 실행할 수 있어요.")
        return

    media = call("POST", f"{user_id}/media_publish", token, creation_id=container["id"])
    result = {"post_id": post_id, "media_id": media["id"]}
    # 게시 직후 먼저 기록하고, 링크는 그다음에 채운다
    record.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    result["permalink"] = call("GET", media["id"], token, fields="permalink").get("permalink")
    record.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    print(f"게시 완료: {result['permalink']}")
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as file:
            file.write(f"## 게시 완료\n\n{result['permalink']}\n")


if __name__ == "__main__":
    main()
