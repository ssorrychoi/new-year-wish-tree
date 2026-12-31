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
deploy.sh       서버 재배포 스크립트
```

## 배포
```bash
cp deploy.env.example deploy.env   # 서버 접속 정보를 채우세요 (git 에서 제외돼요)
./deploy.sh                         # 업로드 → 서비스 재시작 → 헬스체크
```

## 🔒 올리면 안 되는 것
`.env`, `deploy.env` 에는 DB 비밀번호와 서버 접속 정보가 들어 있어서 `.gitignore` 로 제외했어요.
