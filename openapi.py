"""OpenAPI(Swagger) 명세. /openapi.json 으로 제공하고 /docs 에서 Swagger UI로 보여준다."""

KINDS = ["wish"]
COLORS = ["red", "gold", "blue", "green"]


def ref(name):
    return {"$ref": f"#/components/schemas/{name}"}


def json_body(schema, example=None, required=True):
    media = {"schema": schema}
    if example is not None:
        media["example"] = example
    return {"required": required, "content": {"application/json": media}}


def ok(description, schema):
    return {"description": description, "content": {"application/json": {"schema": schema}}}


ERR = ref("Error")
R404 = {"description": "대상을 찾을 수 없음", "content": {"application/json": {"schema": ERR}}}
R403 = {"description": "비밀번호가 맞지 않음 (또는 비밀번호 없이 만든 글)", "content": {"application/json": {"schema": ERR}}}
R400 = {"description": "잘못된 요청", "content": {"application/json": {"schema": ERR}}}

WID = {"name": "wish_id", "in": "path", "required": True, "schema": {"type": "integer"}, "example": 1}
RID = {"name": "reply_id", "in": "path", "required": True, "schema": {"type": "integer"}, "example": 1}
PIN_HEADER = {
    "name": "X-Pin", "in": "header", "required": False, "schema": {"type": "string"},
    "description": "비밀번호를 헤더로 보내도 돼요. (JSON 본문의 `pin`과 둘 중 하나만 있으면 됩니다)",
}

SPEC = {
    "openapi": "3.0.3",
    "info": {
        "title": "새해 소원나무 API",
        "version": "2.0.0",
        "description": (
            "2027 새해 소원나무 API. 소원 글과 응원 답장, 🧧 복 보내기, 덕담 뽑기, 운세 뽑기를 제공해요.\n\n"
            "- **새해 소원나무**에는 **소원만** 적어요. 덕담은 글로 올리는 게 아니라 **덕담 뽑기**로만 나와요.\n"
            "- **로그인 없이** 누구나 글/답장을 **생성·조회·수정·삭제(CRUD)** 할 수 있어요.\n"
            "- 글이나 답장을 만들 때 `pin`(비밀번호)을 정하면, 나중에 **수정·삭제** 때 그 비밀번호가 필요해요.\n"
            "- 비밀번호 없이 만든 글은 수정·삭제할 수 없어요. (조회·🧧복·답장은 가능)\n"
            "- 답장은 **답장 비밀번호** 또는 **원글의 비밀번호**로 수정·삭제할 수 있어요.\n"
            "- 시드로 들어간 예시 소원(운영봇)의 비밀번호는 `0000` 이에요.\n\n"
            "오른쪽 **Try it out** 버튼으로 바로 호출해볼 수 있어요."
        ),
    },
    "servers": [{"url": "/", "description": "현재 서버"}],
    "tags": [
        {"name": "Wishes", "description": "소원나무의 소원 글 CRUD"},
        {"name": "Replies", "description": "응원 답장 CRUD"},
        {"name": "Fun", "description": "덕담 뽑기 · 운세 뽑기 · 통계"},
    ],
    "paths": {
        "/api/wishes": {
            "get": {
                "tags": ["Wishes"], "summary": "소원 목록 조회 (Read)",
                "parameters": [
                    {"name": "q", "in": "query", "schema": {"type": "string"}, "description": "내용·닉네임·소속 검색"},
                    {"name": "sort", "in": "query", "schema": {"type": "string", "enum": ["new", "hot"], "default": "new"},
                     "description": "`new` 최신순, `hot` 🧧 많은 순"},
                ],
                "responses": {"200": ok("글 배열", {"type": "array", "items": ref("Wish")})},
            },
            "post": {
                "tags": ["Wishes"], "summary": "소원 작성 (Create)",
                "requestBody": json_body(ref("WishCreate"), {
                    "nickname": "제이콥", "affil": "3기 백엔드",
                    "message": "올해는 포트폴리오를 끝까지 배포해 볼래요!", "color": "red", "pin": "1234",
                }),
                "responses": {"201": ok("만들어진 소원", ref("Wish")), "400": R400},
            },
        },
        "/api/deokdam": {
            "get": {
                "tags": ["Fun"], "summary": "뽑을 수 있는 덕담 전체",
                "responses": {"200": ok("덕담 배열", {"type": "array", "items": ref("Deokdam")})},
            },
        },
        "/api/deokdam/random": {
            "get": {
                "tags": ["Fun"], "summary": "덕담 뽑기 (무작위 덕담 1개)",
                "parameters": [
                    {"name": "exclude", "in": "query", "schema": {"type": "string"}, "example": "1,2",
                     "description": "이미 뽑은 덕담 id (쉼표 구분). 다 뽑았으면 처음부터 다시 뽑아요."},
                ],
                "responses": {"200": ok("무작위 덕담", ref("Deokdam"))},
            },
        },
        "/api/wishes/{wish_id}": {
            "parameters": [WID],
            "get": {
                "tags": ["Wishes"], "summary": "소원 한 개 조회 (Read)",
                "responses": {"200": ok("글", ref("Wish")), "404": R404},
            },
            "put": {
                "tags": ["Wishes"], "summary": "소원 수정 (Update)",
                "description": "보낸 필드만 바뀌어요. 글 작성 때 정한 비밀번호(`pin`)가 필요해요.",
                "parameters": [PIN_HEADER],
                "requestBody": json_body(ref("WishUpdate"), {"message": "내용을 고쳤어요", "color": "gold", "pin": "1234"}),
                "responses": {"200": ok("수정된 글", ref("Wish")), "400": R400, "403": R403, "404": R404},
            },
            "delete": {
                "tags": ["Wishes"], "summary": "소원 삭제 (Delete)",
                "description": "글의 답장도 함께 삭제돼요.",
                "parameters": [PIN_HEADER],
                "requestBody": json_body(ref("PinBody"), {"pin": "1234"}, required=False),
                "responses": {"200": ok("삭제 완료", ref("Ok")), "403": R403, "404": R404},
            },
        },
        "/api/wishes/{wish_id}/bless": {
            "parameters": [WID],
            "post": {
                "tags": ["Wishes"], "summary": "🧧 복 보내기/취소",
                "description": "비밀번호 없이 누구나 호출할 수 있어요. `undo: true`면 1 줄어요.",
                "requestBody": json_body({"type": "object", "properties": {"undo": {"type": "boolean", "default": False}}}, {"undo": False}, required=False),
                "responses": {"200": ok("현재 복 수", {"type": "object", "properties": {"blessings": {"type": "integer"}}}), "404": R404},
            },
        },
        "/api/wishes/{wish_id}/replies": {
            "parameters": [WID],
            "get": {
                "tags": ["Replies"], "summary": "답장 목록 조회 (Read)",
                "responses": {"200": ok("답장 배열(오래된 순)", {"type": "array", "items": ref("Reply")})},
            },
            "post": {
                "tags": ["Replies"], "summary": "응원 답장 작성 (Create)",
                "requestBody": json_body(ref("ReplyCreate"), {"nickname": "친구", "body": "너도 복 많이 받아!", "pin": "1111"}),
                "responses": {"201": ok("만들어진 답장", ref("Reply")), "400": R400, "404": R404},
            },
        },
        "/api/replies/{reply_id}": {
            "parameters": [RID],
            "get": {
                "tags": ["Replies"], "summary": "답장 한 개 조회 (Read)",
                "responses": {"200": ok("답장", ref("Reply")), "404": R404},
            },
            "put": {
                "tags": ["Replies"], "summary": "답장 수정 (Update)",
                "description": "답장 비밀번호 **또는 원글의 비밀번호**가 필요해요.",
                "parameters": [PIN_HEADER],
                "requestBody": json_body(ref("ReplyUpdate"), {"body": "내용 수정", "pin": "1111"}),
                "responses": {"200": ok("수정된 답장", ref("Reply")), "400": R400, "403": R403, "404": R404},
            },
            "delete": {
                "tags": ["Replies"], "summary": "답장 삭제 (Delete)",
                "description": "답장 비밀번호 **또는 원글의 비밀번호**가 필요해요.",
                "parameters": [PIN_HEADER],
                "requestBody": json_body(ref("PinBody"), {"pin": "1111"}, required=False),
                "responses": {"200": ok("삭제 완료", ref("Ok")), "403": R403, "404": R404},
            },
        },
        "/api/fortune": {
            "get": {
                "tags": ["Fun"], "summary": "운세 뽑기",
                "description": "같은 이름·생년·날짜면 같은 운세가 나와요. 내일 다시 뽑으면 새 운세가 나와요. 재미로만 보세요!",
                "parameters": [
                    {"name": "name", "in": "query", "schema": {"type": "string", "maxLength": 12}, "example": "제이콥", "description": "비우면 '익명'"},
                    {"name": "birth_year", "in": "query", "schema": {"type": "integer", "minimum": 1940, "maximum": 2027}, "example": 1998, "description": "선택. 입력하면 띠 운세가 붙어요"},
                    {"name": "date", "in": "query", "schema": {"type": "string", "format": "date"}, "example": "2027-01-01", "description": "선택. 기본값은 오늘"},
                ],
                "responses": {"200": ok("운세 결과", ref("Fortune"))},
            },
        },
        "/api/stats": {
            "get": {
                "tags": ["Fun"], "summary": "통계",
                "responses": {"200": ok("글 수와 복 수", {
                    "type": "object",
                    "properties": {"wish": {"type": "integer", "description": "걸린 소원 수"}, "blessings": {"type": "integer", "description": "오간 복 수"}, "deokdam": {"type": "integer", "description": "뽑을 수 있는 덕담 수"}},
                })},
            },
        },
    },
    "components": {
        "schemas": {
            "Error": {"type": "object", "properties": {"error": {"type": "string", "example": "비밀번호가 맞지 않아요"}}},
            "Ok": {"type": "object", "properties": {"ok": {"type": "boolean", "example": True}}},
            "PinBody": {"type": "object", "properties": {"pin": {"type": "string", "maxLength": 20, "description": "작성 때 정한 비밀번호"}}},
            "Wish": {
                "type": "object",
                "properties": {
                    "id": {"type": "integer", "example": 1},
                    "kind": {"type": "string", "enum": KINDS, "description": "항상 wish (소원나무에는 소원만 있어요)"},
                    "nickname": {"type": "string"},
                    "affil": {"type": "string", "example": "3기 백엔드"},
                    "recipient": {"type": "string", "description": "사용하지 않아요 (항상 빈 문자열)"},
                    "message": {"type": "string"},
                    "color": {"type": "string", "enum": COLORS, "description": "쪽지 색"},
                    "has_pin": {"type": "boolean", "description": "비밀번호가 설정된 글인지 (true여야 수정·삭제 가능)"},
                    "blessings": {"type": "integer", "description": "🧧 복 수"},
                    "replies": {"type": "integer", "description": "답장 수"},
                    "created_at": {"type": "string", "example": "2026-12-31T23:50:00+00:00", "description": "UTC, ISO 8601"},
                },
            },
            "WishCreate": {
                "type": "object", "required": ["message"],
                "properties": {
                    "message": {"type": "string", "maxLength": 140},
                    "nickname": {"type": "string", "maxLength": 12, "description": "비우면 '익명'"},
                    "affil": {"type": "string", "maxLength": 16, "description": "기수·트랙 등 자유 입력"},
                    "color": {"type": "string", "enum": COLORS, "default": "red"},
                    "pin": {"type": "string", "maxLength": 20, "description": "수정·삭제용 비밀번호 (선택, 없으면 수정·삭제 불가)"},
                },
            },
            "WishUpdate": {
                "type": "object",
                "description": "바꿀 필드만 보내세요. `pin`은 필수예요(헤더 `X-Pin`으로 대체 가능).",
                "properties": {
                    "message": {"type": "string", "maxLength": 140},
                    "nickname": {"type": "string", "maxLength": 12},
                    "affil": {"type": "string", "maxLength": 16},
                    "color": {"type": "string", "enum": COLORS},
                    "pin": {"type": "string", "description": "글 작성 때 정한 비밀번호"},
                },
            },
            "Deokdam": {
                "type": "object",
                "properties": {
                    "id": {"type": "integer", "example": 1},
                    "to": {"type": "string", "example": "우리 모두에게"},
                    "message": {"type": "string"},
                },
            },
            "Reply": {
                "type": "object",
                "properties": {
                    "id": {"type": "integer"}, "wish_id": {"type": "integer"},
                    "nickname": {"type": "string"}, "body": {"type": "string"},
                    "has_pin": {"type": "boolean"}, "created_at": {"type": "string"},
                },
            },
            "ReplyCreate": {
                "type": "object", "required": ["body"],
                "properties": {
                    "body": {"type": "string", "maxLength": 140},
                    "nickname": {"type": "string", "maxLength": 12},
                    "pin": {"type": "string", "maxLength": 20, "description": "답장 수정·삭제용 비밀번호 (선택)"},
                },
            },
            "ReplyUpdate": {
                "type": "object",
                "properties": {
                    "body": {"type": "string", "maxLength": 140},
                    "nickname": {"type": "string", "maxLength": 12},
                    "pin": {"type": "string", "description": "답장 비밀번호 또는 원글 비밀번호"},
                },
            },
            "Fortune": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"}, "date": {"type": "string", "example": "2027-01-01"},
                    "grade": {"type": "string", "enum": ["daegil", "gil", "junggil", "sogil", "malgil"]},
                    "grade_label": {"type": "string", "example": "대길"},
                    "message": {"type": "string"},
                    "scores": {"type": "object", "description": "취업운·인연운·학습운·재물운 (1~5)", "additionalProperties": {"type": "integer"}},
                    "lucky": {"type": "object", "properties": {
                        "color": {"type": "string"}, "color_hex": {"type": "string"},
                        "number": {"type": "integer"}, "language": {"type": "string"}, "commit": {"type": "string"},
                    }},
                    "advice": {"type": "string"},
                    "animal": {"type": "object", "nullable": True, "properties": {
                        "name": {"type": "string"}, "emoji": {"type": "string"}, "text": {"type": "string"},
                    }},
                    "disclaimer": {"type": "string"},
                },
            },
        }
    },
}

SWAGGER_HTML = """<!doctype html>
<html lang="ko">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>새해 소원나무 API 문서</title>
  <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/swagger-ui-dist@5/swagger-ui.css">
  <style>body { margin: 0; } .topbar { display: none; }</style>
</head>
<body>
  <div id="swagger-ui"></div>
  <script src="https://cdn.jsdelivr.net/npm/swagger-ui-dist@5/swagger-ui-bundle.js"></script>
  <script>
    window.ui = SwaggerUIBundle({
      url: "/openapi.json",
      dom_id: "#swagger-ui",
      deepLinking: true,
      tryItOutEnabled: true,
      defaultModelsExpandDepth: 0,
      docExpansion: "list",
    });
  </script>
</body>
</html>
"""
