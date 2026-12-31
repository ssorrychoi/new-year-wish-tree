import base64
import hashlib
import json
import os
import random
import re
import time
from datetime import date as date_cls, timezone
from urllib.parse import unquote, urlparse

import pymysql
import pymysql.cursors
from dotenv import load_dotenv
from flask import Flask, g, has_app_context, jsonify, request
from pymysql.constants import CLIENT
from werkzeug.security import check_password_hash, generate_password_hash

from deokdam import DEOKDAM
from fortune import draw_fortune
from openapi import SPEC, SWAGGER_HTML

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
# 로컬 실행용 .env 를 읽는다. 이미 설정된 환경변수(서버의 /etc/wishapp.env 등)는 덮어쓰지 않는다.
load_dotenv(os.path.join(BASE_DIR, ".env"))
DATABASE_URL = os.environ.get("DATABASE_URL")
if not DATABASE_URL:
    raise SystemExit(
        "DATABASE_URL 이 비어 있어요. bulletin-board/.env 에 MySQL 접속 주소를 적어 주세요.\n"
        "  DATABASE_URL=mysql://user:password@host:3306/dbname\n"
        "  (테이블은 먼저 schema.sql 로 만들어 두어야 해요: mysql -u user -p dbname < schema.sql)"
    )


def _db_config(url):
    u = urlparse(url)
    return dict(host=u.hostname, port=u.port or 3306, user=unquote(u.username or ""),
                password=unquote(u.password or ""), database=u.path.lstrip("/"))


DB_CONFIG = _db_config(DATABASE_URL)

# 새해 소원나무에는 소원(kind='wish')만 적는다. 덕담은 deokdam.py 에서 뽑기로만 나온다.
COLORS = ["red", "gold", "blue", "green"]

app = Flask(__name__, static_folder="static", static_url_path="/static")
app.json.ensure_ascii = False


# ---------------------------------------------------------------- 실행된 SQL 기록
# 화면 오른쪽의 "실행된 SQL" 패널용. 요청 하나가 실행한 쿼리를 모아 X-SQL-Log 헤더(base64 JSON)로 돌려준다.
TABLE_KO = {"wishes": "소원", "replies": "응원 한마디"}
VERB_KO = {"SELECT": "가져오기", "INSERT": "저장하기", "UPDATE": "수정하기", "DELETE": "삭제하기"}
SQL_LOG_MAX_QUERIES = 6
SQL_LOG_MAX_BYTES = 2400  # nginx 응답 헤더 한도(약 4~8KB) 안에 들어오게


def _literal(v):
    """로그에 보여줄 값. 비밀번호 해시는 가리고, 긴 문자열은 줄인다."""
    if v is None:
        return "NULL"
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, (int, float)):
        return str(v)
    t = str(v)
    if re.match(r"^(scrypt|pbkdf2|argon2)[:$]", t):
        return "'(비밀번호 해시)'"
    if len(t) > 40:
        t = t[:40] + "…"
    return "'" + t.replace("'", "''") + "'"


def _label(sql):
    s = " ".join(sql.split())
    verb = s.split(" ", 1)[0].upper()
    # 서브쿼리의 FROM 이 아니라 가장 바깥(마지막) FROM/INTO/UPDATE 의 테이블을 쓴다
    found = re.findall(r"\b(?:FROM|INTO|UPDATE)\s+(\w+)", s, re.I)
    table = TABLE_KO.get(found[-1].lower(), found[-1]) if found else ""
    if verb == "SELECT" and re.match(r"SELECT\s+(COUNT|SUM)\b", s, re.I):
        return f"{table} 통계 내기"
    if verb == "UPDATE" and "blessings" in s:
        return "복 수 바꾸기"
    return f"{table} {VERB_KO.get(verb, verb)}".strip()


class LogCursor(pymysql.cursors.DictCursor):
    """execute 할 때마다 SQL·걸린 시간·행 수를 g.sql_log 에 남긴다."""

    def execute(self, query, params=None):
        t0 = time.perf_counter()
        res = super().execute(query, params)
        if has_app_context() and not str(query).startswith("SET time_zone"):  # 연결 초기화 쿼리는 패널에 안 보인다
            sql = query if isinstance(query, str) else str(query)
            if params:
                it = iter(params if isinstance(params, (list, tuple)) else [params])
                sql = re.sub(r"%s", lambda _m: _literal(next(it, None)), sql)
            g.setdefault("sql_log", []).append(
                {"label": _label(sql), "sql": " ".join(sql.split()), "rows": self.rowcount,
                 "ms": round((time.perf_counter() - t0) * 1000, 1)}
            )
        return res


@app.after_request
def attach_sql_log(resp):
    log = g.get("sql_log")
    if log and request.path.startswith("/api/"):
        log = log[:SQL_LOG_MAX_QUERIES]
        raw = json.dumps(log, ensure_ascii=False)
        while len(raw.encode()) > SQL_LOG_MAX_BYTES and any(len(q["sql"]) > 80 for q in log):
            for q in log:
                if len(q["sql"]) > 80:
                    q["sql"] = q["sql"][: max(80, len(q["sql"]) * 2 // 3)] + " …"
            raw = json.dumps(log, ensure_ascii=False)
        resp.headers["X-SQL-Log"] = base64.b64encode(raw.encode()).decode()
    return resp


class DB:
    """PyMySQL 연결 한 개를 감싸서 db.execute(sql, params) 로 바로 실행할 수 있게 한다."""

    def __init__(self):
        self.conn = pymysql.connect(
            **DB_CONFIG, charset="utf8mb4", autocommit=False, cursorclass=LogCursor,
            client_flag=CLIENT.FOUND_ROWS,          # UPDATE 의 rowcount = 조건에 맞은 행 수
            init_command="SET time_zone = '+00:00'",  # 시간은 UTC 로 저장
        )

    def execute(self, sql, params=None):
        cur = self.conn.cursor()
        cur.execute(sql, params)
        return cur

    def commit(self):
        self.conn.commit()

    def close(self):
        self.conn.close()


def iso(dt):
    """DB 의 DATETIME(UTC, tz 없음)을 'Z' 가 붙은 ISO 8601 로. 브라우저가 UTC 로 읽는다."""
    return dt.replace(tzinfo=timezone.utc).isoformat()


def get_db():
    if "db" not in g:
        g.db = DB()
    return g.db


@app.teardown_appcontext
def close_db(_):
    db = g.pop("db", None)
    if db is not None:
        db.close()


SEEDS = [
    ("wish", "운영봇", "청년취업사관학교", "",
     "[예시] 올해는 포트폴리오 프로젝트 하나를 끝까지 배포해 보고 싶어요!", "blue"),
    ("wish", "운영봇", "청년취업사관학교", "",
     "[예시] 첫 직장에서 좋은 동료를 만나 같이 성장하고 싶어요.", "gold"),
    ("wish", "운영봇", "청년취업사관학교", "",
     "[예시] 코딩 테스트 매일 한 문제, 올해는 끝까지 해내기!", "green"),
]


def init_db():
    """스키마는 schema.sql 로 만든다. 여기서는 빈 DB일 때 예시 글만 넣는다."""
    db = DB()
    try:
        if db.execute("SELECT COUNT(*) AS n FROM wishes").fetchone()["n"] == 0:
            pin = generate_password_hash("0000")
            for kind, nick, affil, rcpt, msg, color in SEEDS:
                db.execute(
                    "INSERT INTO wishes (kind, nickname, affil, recipient, message, color, pin_hash) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s)",
                    (kind, nick, affil, rcpt, msg, color, pin),
                )
        db.commit()
    finally:
        db.close()


WISH_SELECT = (
    "SELECT w.*, (SELECT COUNT(*) FROM replies r WHERE r.wish_id = w.id) AS reply_count FROM wishes w"
)


def wish_dict(r):
    return {
        "id": r["id"],
        "kind": r["kind"],
        "nickname": r["nickname"],
        "affil": r["affil"],
        "recipient": r["recipient"],
        "message": r["message"],
        "color": r["color"],
        "has_pin": bool(r["pin_hash"]),
        "blessings": r["blessings"],
        "replies": r["reply_count"],
        "created_at": iso(r["created_at"]),
    }


def reply_dict(r):
    return {
        "id": r["id"],
        "wish_id": r["wish_id"],
        "nickname": r["nickname"],
        "body": r["body"],
        "has_pin": bool(r["pin_hash"]),
        "created_at": iso(r["created_at"]),
    }


def clean(data, key, limit):
    return str(data.get(key, "")).strip()[:limit]


def get_pin():
    """비밀번호는 JSON 본문의 pin 또는 X-Pin 헤더로 받는다."""
    body = request.get_json(silent=True) or {}
    return str(body.get("pin") or request.headers.get("X-Pin", ""))


def pin_ok(pin_hash, pin):
    return bool(pin_hash) and check_password_hash(pin_hash, pin)


def fetch_wish(wid):
    return get_db().execute(WISH_SELECT + " WHERE w.id = %s", (wid,)).fetchone()


# ---------------------------------------------------------------- pages / docs
@app.get("/")
def index():
    return app.send_static_file("index.html")


@app.get("/openapi.json")
def openapi_json():
    return jsonify(SPEC)


@app.get("/docs")
def docs():
    return SWAGGER_HTML


# ---------------------------------------------------------------- wishes
@app.get("/api/wishes")
def list_wishes():
    where, args = ["w.kind = 'wish'"], []
    q = request.args.get("q", "").strip()
    if q:
        like = f"%{q}%"
        where.append("(w.message LIKE %s OR w.nickname LIKE %s OR w.affil LIKE %s)")
        args += [like] * 3
    sql = WISH_SELECT + " WHERE " + " AND ".join(where)
    sql += " ORDER BY w.blessings DESC, w.id DESC" if request.args.get("sort") == "hot" else " ORDER BY w.id DESC"
    rows = get_db().execute(sql, args).fetchall()
    return jsonify([wish_dict(r) for r in rows])


@app.post("/api/wishes")
def create_wish():
    d = request.get_json(silent=True) or {}
    message = clean(d, "message", 140)
    if not message:
        return jsonify(error="소원을 적어주세요"), 400
    color = d.get("color") if d.get("color") in COLORS else "red"
    pin = clean(d, "pin", 20)
    db = get_db()
    cur = db.execute(
        "INSERT INTO wishes (kind, nickname, affil, recipient, message, color, pin_hash) "
        "VALUES ('wish',%s,%s,'',%s,%s,%s)",
        (
            clean(d, "nickname", 12) or "익명", clean(d, "affil", 16),
            message, color, generate_password_hash(pin) if pin else None,
        ),
    )
    new_id = cur.lastrowid
    db.commit()
    return jsonify(wish_dict(fetch_wish(new_id))), 201


@app.get("/api/wishes/<int:wid>")
def get_wish(wid):
    row = fetch_wish(wid)
    if row is None:
        return jsonify(error="not found"), 404
    return jsonify(wish_dict(row))


def guard_wish(wid):
    row = get_db().execute("SELECT * FROM wishes WHERE id = %s", (wid,)).fetchone()
    if row is None:
        return None, (jsonify(error="not found"), 404)
    if not pin_ok(row["pin_hash"], get_pin()):
        return None, (jsonify(error="비밀번호가 맞지 않아요"), 403)
    return row, None


@app.put("/api/wishes/<int:wid>")
def update_wish(wid):
    row, err = guard_wish(wid)
    if err:
        return err
    d = request.get_json(silent=True) or {}
    color = d.get("color", row["color"])
    if color not in COLORS:
        return jsonify(error="color가 올바르지 않아요"), 400
    message = clean(d, "message", 140) if "message" in d else row["message"]
    if not message:
        return jsonify(error="내용은 비울 수 없어요"), 400
    nickname = (clean(d, "nickname", 12) or "익명") if "nickname" in d else row["nickname"]
    affil = clean(d, "affil", 16) if "affil" in d else row["affil"]
    db = get_db()
    db.execute(
        "UPDATE wishes SET color=%s, message=%s, nickname=%s, affil=%s WHERE id=%s",
        (color, message, nickname, affil, wid),
    )
    db.commit()
    return jsonify(wish_dict(fetch_wish(wid)))


@app.delete("/api/wishes/<int:wid>")
def delete_wish(wid):
    _, err = guard_wish(wid)
    if err:
        return err
    db = get_db()
    db.execute("DELETE FROM wishes WHERE id = %s", (wid,))
    db.commit()
    return jsonify(ok=True)


@app.post("/api/wishes/<int:wid>/bless")
def bless(wid):
    """🧧 복 보내기. undo: true 면 취소."""
    delta = -1 if (request.get_json(silent=True) or {}).get("undo") else 1
    db = get_db()
    db.execute(
        "UPDATE wishes SET blessings = GREATEST(CAST(blessings AS SIGNED) + %s, 0) WHERE id = %s",
        (delta, wid),
    )
    db.commit()
    row = db.execute("SELECT blessings FROM wishes WHERE id = %s", (wid,)).fetchone()
    if row is None:
        return jsonify(error="not found"), 404
    return jsonify(blessings=row["blessings"])


# ---------------------------------------------------------------- replies
@app.get("/api/wishes/<int:wid>/replies")
def list_replies(wid):
    rows = get_db().execute("SELECT * FROM replies WHERE wish_id = %s ORDER BY id", (wid,)).fetchall()
    return jsonify([reply_dict(r) for r in rows])


@app.post("/api/wishes/<int:wid>/replies")
def add_reply(wid):
    d = request.get_json(silent=True) or {}
    body = clean(d, "body", 140)
    if not body:
        return jsonify(error="응원 한마디를 적어주세요"), 400
    db = get_db()
    if db.execute("SELECT 1 FROM wishes WHERE id = %s", (wid,)).fetchone() is None:
        return jsonify(error="not found"), 404
    pin = clean(d, "pin", 20)
    cur = db.execute(
        "INSERT INTO replies (wish_id, nickname, body, pin_hash) VALUES (%s,%s,%s,%s)",
        (wid, clean(d, "nickname", 12) or "익명", body, generate_password_hash(pin) if pin else None),
    )
    db.commit()
    row = db.execute("SELECT * FROM replies WHERE id = %s", (cur.lastrowid,)).fetchone()
    return jsonify(reply_dict(row)), 201


def guard_reply(rid):
    """답장 수정/삭제: 답장 비밀번호 또는 원글의 비밀번호면 허용."""
    db = get_db()
    row = db.execute("SELECT * FROM replies WHERE id = %s", (rid,)).fetchone()
    if row is None:
        return None, (jsonify(error="not found"), 404)
    pin = get_pin()
    wish = db.execute("SELECT pin_hash FROM wishes WHERE id = %s", (row["wish_id"],)).fetchone()
    if pin_ok(row["pin_hash"], pin) or (wish and pin_ok(wish["pin_hash"], pin)):
        return row, None
    return None, (jsonify(error="비밀번호가 맞지 않아요"), 403)


@app.get("/api/replies/<int:rid>")
def get_reply(rid):
    row = get_db().execute("SELECT * FROM replies WHERE id = %s", (rid,)).fetchone()
    if row is None:
        return jsonify(error="not found"), 404
    return jsonify(reply_dict(row))


@app.put("/api/replies/<int:rid>")
def update_reply(rid):
    row, err = guard_reply(rid)
    if err:
        return err
    d = request.get_json(silent=True) or {}
    body = clean(d, "body", 140) if "body" in d else row["body"]
    if not body:
        return jsonify(error="내용은 비울 수 없어요"), 400
    nickname = (clean(d, "nickname", 12) or "익명") if "nickname" in d else row["nickname"]
    db = get_db()
    db.execute("UPDATE replies SET nickname = %s, body = %s WHERE id = %s", (nickname, body, rid))
    db.commit()
    return jsonify(reply_dict(db.execute("SELECT * FROM replies WHERE id = %s", (rid,)).fetchone()))


@app.delete("/api/replies/<int:rid>")
def delete_reply(rid):
    _, err = guard_reply(rid)
    if err:
        return err
    db = get_db()
    db.execute("DELETE FROM replies WHERE id = %s", (rid,))
    db.commit()
    return jsonify(ok=True)


# ---------------------------------------------------------------- fortune / stats
@app.get("/api/fortune")
def fortune():
    """운세 뽑기. 같은 이름·생년·날짜면 같은 운세가 나온다."""
    name = request.args.get("name", "").strip()[:12] or "익명"
    birth = request.args.get("birth_year", "").strip()
    birth_year = int(birth) if birth.isdigit() and 1940 <= int(birth) <= 2027 else None
    day = request.args.get("date", "").strip()
    try:
        day = date_cls.fromisoformat(day).isoformat()
    except ValueError:
        day = date_cls.today().isoformat()
    seed = int(hashlib.md5(f"{name}|{birth_year}|{day}".encode()).hexdigest(), 16)
    return jsonify(draw_fortune(name, birth_year, day, random.Random(seed)))


@app.get("/api/deokdam")
def list_deokdam():
    """뽑을 수 있는 덕담 전체."""
    return jsonify(DEOKDAM)


@app.get("/api/deokdam/random")
def random_deokdam():
    """덕담 뽑기: 무작위 덕담 한 개. exclude=1,2,3 으로 이미 뽑은 것을 제외한다."""
    exclude = {int(x) for x in request.args.get("exclude", "").split(",") if x.strip().isdigit()}
    pool = [d for d in DEOKDAM if d["id"] not in exclude] or DEOKDAM  # 다 뽑았으면 처음부터
    return jsonify(random.choice(pool))


@app.get("/api/stats")
def stats():
    row = get_db().execute(
        "SELECT COUNT(*) AS wish, COALESCE(SUM(blessings),0) AS blessings FROM wishes WHERE kind = 'wish'"
    ).fetchone()
    return jsonify(wish=row["wish"], blessings=int(row["blessings"]), deokdam=len(DEOKDAM))


init_db()

if __name__ == "__main__":
    app.run(debug=True, port=int(os.environ.get("PORT", 5001)))
