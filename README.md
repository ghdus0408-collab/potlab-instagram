# 피오티랩 인스타그램 게시

카드뉴스를 확인하고 승인하면 @potlab_korea에 게시합니다.

## 게시 방법

1. `posts/게시물ID/` 폴더에 `01.jpg`, `02.jpg` … 이미지와 `caption.txt`를 넣습니다. 릴스는 이미지 대신 `reel.mp4` 하나만 넣습니다.
2. **Actions → 인스타그램 게시 → Run workflow**를 누릅니다.
3. `mode`를 **check**로 실행합니다. 게시하지 않고 점검만 합니다.
4. 점검이 통과하면 `mode`를 **publish**로 바꾸고 `confirm`에 `승인`을 적어 실행합니다.

## 꼭 지킬 것

- 액세스 토큰은 **Settings → Secrets and variables → Actions**에 `IG_ACCESS_TOKEN` 이름으로만 저장합니다. 파일이나 채팅에 적지 않습니다.
- 이 저장소는 공개입니다. 환자 정보, 회의자료, 매뉴얼 PDF, 매출 자료를 올리지 않습니다.
- 토큰이 만료되면 Meta 앱 대시보드(API setup with Unified login)에서 새로 발급해 교체합니다.
- 참여 유도 댓글은 게시 후 직접 답니다.
