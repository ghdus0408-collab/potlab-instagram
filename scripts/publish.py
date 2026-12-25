"""승인된 카드뉴스(JPG 2~20장)나 릴스(MP4 1개)를 @potlab_korea에 게시한다.

MODE=check   : 계정, 이미지, 캡션을 점검하고 게시 준비까지만 한다 (게시 안 함)
MODE=publish : CONFIRM 값이 '승인'일 때만 실제로 게시하고 첫 댓글과 대댓글을 단다
MODE=comment : 이미 게시한 글에 빠진 댓글과 대댓글만 단다 (CONFIRM '승인' 필요)
MODE=delete_reply : 기록된 대댓글 1개만 지운다 (CONFIRM '승인' 필요)
MODE=replace_comment : 첫 댓글과 대댓글을 지우고 지금 파일 내용으로 다시 단다 (CONFIRM '승인' 필요)
                       다른 사람의 답글이 있으면 지우지 않고 멈춘다

comment.txt = 첫 댓글, reply.txt = 그 아래 대댓글(해시태그). 둘 다 없으면 달지 않는다.
ai-label.txt가 있으면(내용은 비워도 됨) 인스타그램 공식 AI 표시를 켜고 게시한다.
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


class ApiError(Exception):
    pass


def stop(message):
    print(f"::error::{message}")
    sys.exit(1)


def request_api(method, path, token, **params):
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
        raise ApiError(f"인스타그램이 요청을 거절했어요 ({error.code}): {detail}")
    except (urllib.error.URLError, TimeoutError) as error:
        raise ApiError(f"인스타그램에 연결하지 못했어요: {error}")


def call(method, path, token, **params):
    try:
        return request_api(method, path, token, **params)
    except ApiError as error:
        stop(error)


def read_text(path):
    return path.read_text(encoding="utf-8").strip() if path.exists() else ""


def save(record, result):
    record.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")


def check_comment_permission(token):
    try:
        data = request_api("GET", "me/permissions", token).get("data", [])
    except ApiError as error:
        print(f"::warning::댓글 권한을 확인하지 못했어요: {error}")
        return
    granted = {p.get("permission") for p in data if p.get("status") == "granted"}
    if "instagram_manage_comments" in granted:
        print("댓글 권한: 있음")
    else:
        print("::warning::댓글 권한(instagram_manage_comments)이 없어요. 게시는 되지만 댓글은 못 달아요.")


def add_comments(record, result, comment, reply, token):
    """댓글이 실패해도 게시물은 이미 올라갔으므로 멈추지 않고 기록만 남긴다."""
    try:
        if comment and not result.get("comment_id"):
            # 응답을 못 받고 실제로는 달린 경우의 중복 방지
            found = request_api("GET", f"{result['media_id']}/comments", token, fields="id,text")
            same = [c["id"] for c in found.get("data", []) if (c.get("text") or "").strip() == comment]
            result["comment_id"] = same[0] if same else request_api(
                "POST", f"{result['media_id']}/comments", token, message=comment)["id"]
            save(record, result)
            print("첫 댓글 완료")
        if reply and not result.get("reply_id"):
            found = request_api("GET", f"{result['comment_id']}/replies", token, fields="id,text")
            same = [c["id"] for c in found.get("data", []) if (c.get("text") or "").strip() == reply]
            result["reply_id"] = same[0] if same else request_api(
                "POST", f"{result['comment_id']}/replies", token, message=reply)["id"]
            save(record, result)
            print("대댓글 완료")
        return True
    except ApiError as error:
        print(f"::warning::게시물은 올라갔지만 댓글을 다 달지 못했어요: {error}")
        return False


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
    if mode not in ("check", "publish", "comment", "delete_reply", "replace_comment"):
        stop("mode는 check, publish, comment, delete_reply, replace_comment 중 하나여야 해요.")
    if mode != "check" and os.environ.get("CONFIRM", "").strip() != "승인":
        stop("실제 게시하려면 confirm 칸에 '승인'이라고 적어 주세요.")
    if not token:
        stop("IG_ACCESS_TOKEN이 없어요. GitHub Secrets에 등록해 주세요.")

    folder = Path("posts") / post_id
    record = folder / "published.json"
    comment = read_text(folder / "comment.txt")
    reply = read_text(folder / "reply.txt")
    if reply and not comment:
        stop("reply.txt를 달려면 comment.txt도 있어야 해요.")
    hashtags = re.findall(r"#\w+", "\n".join([read_text(folder / "caption.txt"), comment, reply]))
    if len(hashtags) > 5:
        stop(f"해시태그는 캡션과 댓글을 합쳐 5개까지예요. 지금은 {len(hashtags)}개예요.")
    if mode == "delete_reply":
        result = json.loads(read_text(record) or "{}")
        if not result.get("reply_id"):
            stop("지울 대댓글 기록이 없어요.")
        if not call("DELETE", result["reply_id"], token).get("success"):
            stop("대댓글이 지워졌는지 확인하지 못했어요.")
        del result["reply_id"]
        save(record, result)
        left = call("GET", f"{result['comment_id']}/replies", token, fields="id").get("data", [])
        print(f"대댓글 삭제 완료 (첫 댓글에 남은 답글 {len(left)}개)")
        return
    if mode == "replace_comment":
        result = json.loads(read_text(record) or "{}")
        old = result.get("comment_id")
        if not old or not comment:
            stop("첫 댓글 기록과 comment.txt가 모두 있어야 바꿀 수 있어요.")
        replies = call("GET", f"{old}/replies", token, fields="id").get("data", [])
        others = [c for c in replies if c["id"] != result.get("reply_id")]
        if others:
            stop(f"다른 답글이 {len(others)}개 있어서 지우지 않았어요.")
        if not call("DELETE", old, token).get("success"):
            stop("첫 댓글이 지워졌는지 확인하지 못했어요.")
        result.pop("comment_id")
        result.pop("reply_id", None)
        save(record, result)
        print("이전 첫 댓글 삭제 완료")
        if not add_comments(record, result, comment, reply, token):
            sys.exit(1)
        return
    if mode == "comment":
        if not record.exists() or not comment:
            stop("게시 기록과 comment.txt가 모두 있어야 댓글을 달 수 있어요.")
        result = json.loads(record.read_text(encoding="utf-8"))
        if not add_comments(record, result, comment, reply, token):
            sys.exit(1)
        return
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

    check_comment_permission(token)

    # 기록 저장 전에 실행이 끊긴 경우의 중복 게시 방지
    recent = call("GET", f"{user_id}/media", token, fields="caption,permalink", limit="25")
    for media in recent.get("data", []):
        if (media.get("caption") or "").strip() == caption:
            stop(f"같은 캡션의 게시물이 이미 있어요: {media.get('permalink')}")

    ai = {"is_ai_generated": "true"} if (folder / "ai-label.txt").exists() else {}
    print(f"AI 표시: {'켬' if ai else '끔'}")

    base = (
        f"https://raw.githubusercontent.com/{os.environ['GITHUB_REPOSITORY']}"
        f"/{os.environ['GITHUB_SHA']}/posts/{post_id}/"
    )
    if videos:
        container = call(
            "POST", f"{user_id}/media", token, media_type="REELS",
            video_url=base + urllib.parse.quote(videos[0].name),
            cover_url=base + cover.name, caption=caption, share_to_feed="true", **ai,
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
            media_type="CAROUSEL", children=",".join(children), caption=caption, **ai,
        )
        wait_until_ready(container["id"], token)

    if mode == "check":
        print("점검 통과: 게시하지 않았어요. 이제 publish로 실행할 수 있어요.")
        return

    media = call("POST", f"{user_id}/media_publish", token, creation_id=container["id"])
    result = {"post_id": post_id, "media_id": media["id"]}
    # 게시 직후 먼저 기록하고, 링크는 그다음에 채운다
    save(record, result)
    result["permalink"] = call("GET", media["id"], token, fields="permalink").get("permalink")
    save(record, result)
    print(f"게시 완료: {result['permalink']}")
    if ai:
        try:
            shown = request_api("GET", media["id"], token, fields="is_ai_generated").get("is_ai_generated")
        except ApiError as error:
            shown = error
        print("AI 표시 확인: 켜짐" if shown is True else f"::warning::AI 표시가 켜졌는지 확인하지 못했어요. 앱에서 봐 주세요: {shown}")
    add_comments(record, result, comment, reply, token)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as file:
            file.write(f"## 게시 완료\n\n{result['permalink']}\n")


if __name__ == "__main__":
    main()
