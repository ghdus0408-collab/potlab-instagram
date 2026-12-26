# 인스타그램 인사이트

Actions의 ‘인스타그램 인사이트’를 main에서 수동 실행하면 최근 게시물 최대 25개를 조회한다. 매시 17분(UTC)에 예약한 실행은 게시 후 24~27시간, 168~171시간인 게시물만 기록한다. 지연이나 누락이 가능하다. 같은 게시물·구간에서 가장 이른 기록을 사용한다. 과거 시점의 수치는 소급되지 않는다.

기존 IG_ACCESS_TOKEN을 사용한다. 게시 권한과 별도로 Meta 앱과 토큰에 instagram_manage_insights 등 해당 계정의 조회 권한이 필요하다. 조회 실패와 빈 값은 0으로 해석하지 않는다. ig_reels_avg_watch_time은 밀리초다. follows는 제공되는 경우에만 사용한다.

공개 저장소이므로 결과는 scripts/insights-public.pem으로 암호화하고 30일 동안 GitHub Actions에 보관한다. 비공개 키는 저장소와 별도로 소유자가 안전하게 백업해야 한다. 분실하면 과거 결과를 복구할 수 없다. 공개 인증서 교체 시 새 키로 수집한 자료만 새 키로 읽을 수 있다. 원본 JSON과 개인 키를 커밋하지 않는다.

저장소 밖의 비공개 폴더에서 실행 번호와 개인 키 경로를 지정한다.

```sh
umask 077
gh run download RUN_ID -R ghdus0408-collab/potlab-instagram -n encrypted-insights
openssl cms -decrypt -binary -inform DER -in insights.cms -inkey /private/key.pem -out report.json
```
