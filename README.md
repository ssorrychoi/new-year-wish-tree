# 🌅 새해 소원나무

새해 소원을 나무에 걸고, 덕담을 뽑고, 올해의 운세를 보는 작은 웹 서비스예요.
소원은 나무에 매달린 쪽지로 보이고, 화면 오른쪽에는 서버가 실행한 SQL이 실시간으로 쌓여요.

## 기능
- 🌳 **소원나무** — 소원이 나무에 걸린 쪽지로 표시돼요. 🧧 복 보내기, 응원 한마디(댓글), 비밀번호로 삭제
- 🎁 **덕담 뽑기** — 무작위 덕담 한 개 뽑기
- 🔮 **운세 뽑기** — 이름·생년·날짜가 같으면 같은 운세
- `{ }` **실행된 SQL 패널** — 요청마다 실행된 쿼리·소요 시간·행 수 (비밀번호 해시는 가려져요)
- `/docs` — Swagger API 문서

## 기술 스택
Flask · PyMySQL · MySQL 8 · 바닐라 JS/CSS · gunicorn + nginx

## 로컬 실행
```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
mysql -u <user> -p <dbname> < schema.sql      # 테이블 만들기
cp .env.example .env                            # DATABASE_URL 을 채우세요
.venv/bin/python app.py                         # http://127.0.0.1:5001
```

## 구조
```
app.py          Flask 앱 (API, SQL 로그 헤더)
schema.sql      MySQL 스키마 (wishes, replies)
deokdam.py      덕담 목록          fortune.py   운세 생성
openapi.py      Swagger 명세       static/      프론트 (HTML/JS/CSS)
deploy.sh       내 PC 에서 직접 재배포하는 스크립트
server/         서버에 설치하는 배포 스크립트 (CI 가 sudo 로 실행)
.github/        GitHub Actions 워크플로
```

## 배포
```bash
cp deploy.env.example deploy.env   # 서버 접속 정보를 채우세요 (git 에서 제외돼요)
./deploy.sh                         # 업로드 → 서비스 재시작 → 헬스체크
```

## 자동 배포 (GitHub Actions)
`main` 에 push 하면 `.github/workflows/deploy.yml` 이 서버에 자동 배포해요.
문법 검사 → 배포 전용 계정(`deploy`)으로 업로드 → `wishapp-deploy` 실행 → 외부 헬스체크.
헬스체크에 실패하면 직전 버전으로 자동 롤백해요.

- 서버 쪽 스크립트: `server/wishapp-deploy` (서버의 `/usr/local/bin/` 에 설치돼요)
- `deploy` 계정은 이 스크립트 **하나만** sudo 로 실행할 수 있어요. sudo 비밀번호는 GitHub 에 넣지 않아요.
- GitHub Secrets: `DEPLOY_HOST`, `DEPLOY_SSH_KEY`, `DEPLOY_KNOWN_HOSTS`

새 서버에 처음 설정할 때:
```bash
ssh-keygen -t ed25519 -N "" -f ci_key                 # 배포 전용 키 (개인키는 GitHub Secrets 에만 둬요)
scp -r server ci_key.pub 사용자@서버:/tmp/            # 서버로 복사
ssh 사용자@서버 'sudo bash /tmp/server/setup-ci.sh /tmp/ci_key.pub'
# 서버가 AllowUsers 로 접속을 제한한다면 deploy 를 추가하고 sshd reload (스크립트가 안내해요)
gh secret set DEPLOY_SSH_KEY < ci_key                 # 이후 ci_key 파일은 지우세요
gh secret set DEPLOY_KNOWN_HOSTS < <(ssh-keyscan -t ed25519 서버IP)
printf '%s' 서버IP | gh secret set DEPLOY_HOST
```

## 🔒 올리면 안 되는 것
`.env`, `deploy.env` 에는 DB 비밀번호와 서버 접속 정보가 들어 있어서 `.gitignore` 로 제외했어요.
