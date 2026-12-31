#!/usr/bin/env bash
# GitHub Actions 가 배포할 때 쓰는 서버 쪽 준비. 서버에서 root(sudo)로 한 번 실행한다.
#   사용: sudo bash setup-ci.sh /path/to/ci_key.pub
#   - deploy 계정 생성(키 로그인 전용, restrict 로 포워딩·pty 차단)
#   - /usr/local/bin/wishapp-deploy 설치 + 그 스크립트 하나만 sudo 허용
set -euo pipefail
PUB="${1:?공개키 파일 경로를 넘겨 주세요: sudo bash setup-ci.sh ci_key.pub}"
HERE="$(cd "$(dirname "$0")" && pwd)"

id deploy >/dev/null 2>&1 || adduser --disabled-password --gecos "GitHub Actions deploy" deploy >/dev/null
install -d -m 700 -o deploy -g deploy /home/deploy/.ssh
install -d -m 755 -o deploy -g deploy /home/deploy/stage
echo "restrict $(cat "$PUB")" > /home/deploy/.ssh/authorized_keys
chown deploy:deploy /home/deploy/.ssh/authorized_keys && chmod 600 /home/deploy/.ssh/authorized_keys

install -m 755 -o root -g root "$HERE/wishapp-deploy" /usr/local/bin/wishapp-deploy
echo 'deploy ALL=(root) NOPASSWD: /usr/local/bin/wishapp-deploy' > /etc/sudoers.d/wishapp-deploy
chmod 440 /etc/sudoers.d/wishapp-deploy
visudo -cf /etc/sudoers.d/wishapp-deploy

echo
echo "완료. 마지막으로 sshd 가 deploy 계정을 받아들이게 해야 해요."
echo "  AllowUsers 로 접속을 제한해 둔 서버라면 목록에 deploy 를 추가하세요:"
echo "    예) /etc/ssh/sshd_config.d/*.conf 의 'AllowUsers linuxuser' → 'AllowUsers linuxuser deploy'"
echo "    sudo sshd -t && sudo systemctl reload ssh"
echo "  (AllowUsers 가 없는 서버면 이 단계는 필요 없어요)"
