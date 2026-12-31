#!/usr/bin/env bash
# 이 저장소를 Vultr 서버(/opt/wishapp)에 재배포한다.
#   사용: ./deploy.sh
# 접속 정보(HOST, PORT, ID, SSH_KEY, SUDO_PW)는 저장소에 올리지 않는 파일에서 읽는다.
#   기본: 이 폴더의 deploy.env (git 에서 제외됨)   /   다른 위치: DEPLOY_ENV=/path/to/file ./deploy.sh
#   형식은 deploy.env.example 참고.
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
SRC="${SRC:-$HERE}"
APP_DIR=/opt/wishapp
SERVICE=wishapp

ENV_FILE="${DEPLOY_ENV:-$HERE/deploy.env}"
[ -f "$ENV_FILE" ] || { echo "접속 정보 파일이 없어요: $ENV_FILE (deploy.env.example 참고)" >&2; exit 1; }
set -a; . "$ENV_FILE"; set +a
SSH=(ssh -i "$SSH_KEY" -o BatchMode=yes -p "$PORT")
STAGE="/tmp/wishapp_src.$$"

echo "▶ 업로드: $SRC → $ID@$HOST:$STAGE"
rsync -az --delete -e "${SSH[*]}" \
  --exclude '.venv' --exclude '__pycache__' --exclude '*.db' --exclude '*.bak' \
  --exclude '.env' --exclude '.env.*' --exclude 'deploy.env' --exclude 'deploy.env.*' --exclude 'deploy.sh' \
  --exclude '.git' --exclude 'server' --exclude '.gitignore' --exclude 'README.md' \
  --exclude archive --exclude reports --exclude research_notes --exclude '.DS_Store' \
  "$SRC/" "$ID@$HOST:$STAGE/"

echo "▶ 서버 반영 및 재시작"
REMOTE_SH="$STAGE.sh"
"${SSH[@]}" "$ID@$HOST" "cat > $REMOTE_SH" <<REMOTE
set -euo pipefail
cd $APP_DIR
# requirements.txt 가 바뀐 경우에만 패키지 설치
if ! cmp -s $STAGE/requirements.txt requirements.txt; then
  echo "  requirements 변경 감지 → pip install"
  NEED_PIP=1
fi
# .venv 는 건드리지 않고 코드만 동기화
rsync -a --delete --exclude .venv --exclude __pycache__ --exclude .env $STAGE/ $APP_DIR/
rm -rf $STAGE
[ "\${NEED_PIP:-0}" = 1 ] && $APP_DIR/.venv/bin/pip install -q -r requirements.txt gunicorn
chown -R www-data:www-data $APP_DIR
systemctl restart $SERVICE
for i in 1 2 3 4 5 6 7 8 9 10; do
  code=\$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8000/api/stats || true)
  [ "\$code" = 200 ] && break
  sleep 1
done
if [ "\$code" != 200 ]; then
  echo "✗ 헬스체크 실패 (HTTP \$code). 로그:" >&2
  journalctl -u $SERVICE -n 30 --no-pager >&2
  exit 1
fi
echo "  서비스 상태: \$(systemctl is-active $SERVICE)"
REMOTE
# stdin 으로는 sudo 비밀번호만 보낸다 (스크립트는 파일로 실행)
printf '%s\n' "$SUDO_PW" | "${SSH[@]}" "$ID@$HOST" "sudo -S -p '' bash $REMOTE_SH; rc=\$?; rm -f $REMOTE_SH; exit \$rc"

echo "▶ 외부 확인 (HTTPS)"
SITE_HOST="${SITE_HOST:-$HOST}"   # 기본은 IP(HTTPS). 도메인을 쓰면 접속 정보 파일에 SITE_HOST=example.com 추가
code=$(curl -s -m 10 -o /dev/null -w '%{http_code}' "https://$SITE_HOST/api/stats" || true)
[ "$code" = 200 ] && echo "✓ 배포 완료: https://$SITE_HOST/" || { echo "✗ 외부 응답 HTTP $code" >&2; exit 1; }
