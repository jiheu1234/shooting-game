import asyncio
import json
import uuid
import time

from online_config import (
    SUPABASE_URL,
    SUPABASE_PUBLISHABLE_KEY,
)


# 브라우저에서 Supabase와 통신
class ServerError(RuntimeError):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


async def request_server(path, data=None, method="POST", token=None):
    from platform import window

    request_id = uuid.uuid4().hex
    url = SUPABASE_URL.rstrip("/") + path

    options = {
        "method": method,
        "headers": {
            "apikey": SUPABASE_PUBLISHABLE_KEY,
            "Content-Type": "application/json",
        },
        "body": json.dumps(data),
        "credentials": "omit",
    }

    if data is None:
        options.pop("body", None)
    if token:
        options["headers"]["Authorization"] = "Bearer " + token

    # 통신 결과를 잠시 보관할 공간
    window.eval(
        "window.__game_requests = window.__game_requests || {};"
    )

    # 브라우저의 비동기 통신 시작
    script = """
    (async () => {
        const id = %s;
        const controller = new AbortController();

        const timer = setTimeout(
            () => controller.abort(),
            15000
        );

        try {
            const options = %s;
            options.signal = controller.signal;

            const response = await fetch(%s, options);
            const text = await response.text();

            window.__game_requests[id] = {
                status: response.status,
                text: text
            };
        } catch (error) {
            window.__game_requests[id] = {
                status: 0,
                text: ""
            };
        } finally {
            clearTimeout(timer);
        }
    })();
    """ % (
        json.dumps(request_id),
        json.dumps(options),
        json.dumps(url),
    )

    window.eval(script)

    try:
        # 기다리는 동안 게임의 다른 작업은 계속 진행
        for _ in range(400):
            result = window.eval(
                "JSON.stringify("
                f"window.__game_requests[{json.dumps(request_id)}]"
                ")"
            )

            if result:
                response = json.loads(str(result))
                break

            await asyncio.sleep(0.05)
        else:
            raise RuntimeError("서버 응답 시간이 초과됐습니다.")

        if response["status"] == 0:
            raise RuntimeError("인터넷 연결을 확인해 주세요.")

        body = json.loads(response["text"] or "{}")

        if not 200 <= response["status"] < 300:
            message = (
                body.get("msg")
                or body.get("message")
                or body.get("error_description")
                or body.get("error")
                or "요청을 처리하지 못했습니다."
            )

            if body.get("code") in ("user_already_exists", "email_exists") or "already registered" in message.lower():
                message = "이미 가입한 이메일입니다. 로그인해 주세요."
            raise ServerError(response["status"], message)

        return body

    finally:
        # 통신 결과는 사용 후 제거
        window.eval(
            f"delete window.__game_requests[{json.dumps(request_id)}];"
        )


# 로그인 정보는 메모리에만 보관하고, 기록은 Supabase에 저장합니다.
FIELDS = ("score", "survival", "level", "kills", "stage")


class OnlineAccounts:
    def __init__(self):
        self.user = None
        self.access_token = None
        self.refresh_token = None
        self.expires_at = 0
        self.records = None
        self._auth_lock = asyncio.Lock()

    def remember_session(self, result):
        self.user = result.get("user") or self.user
        self.access_token = result["access_token"]
        self.refresh_token = result.get("refresh_token") or self.refresh_token
        self.expires_at = time.time() + result.get("expires_in", 3600)

    async def authorized(self, path, data=None, method="POST"):
        async with self._auth_lock:
            if not self.access_token:
                raise RuntimeError("먼저 로그인해 주세요.")
            if time.time() >= self.expires_at - 60:
                await self._refresh()
            try:
                return await request_server(path, data, method, self.access_token)
            except ServerError as error:
                if error.status != 401:
                    raise
                await self._refresh()
                return await request_server(path, data, method, self.access_token)

    async def _refresh(self):
        result = await request_server(
            "/auth/v1/token?grant_type=refresh_token",
            {"refresh_token": self.refresh_token},
        )
        self.remember_session(result)

    async def _complete_login(self, result):
        self.remember_session(result)
        self.records = OnlineRecords(self)
        try:
            await self.records.load()
        except Exception:
            self.user = self.access_token = self.refresh_token = None
            self.records = None
            raise RuntimeError("기록을 불러오지 못했습니다. 잠시 후 다시 로그인해 주세요.")

    async def signup(self, email, password):
        if self.access_token:
            raise RuntimeError("다른 계정으로 가입하려면 먼저 로그아웃해 주세요.")
        email = email.strip().lower()
        if "@" not in email:
            raise ValueError("이메일 형식을 확인해 주세요.")
        if len(password) < 8:
            raise ValueError("비밀번호를 8자 이상 입력해 주세요.")
        result = await request_server(
            "/auth/v1/signup", {"email": email, "password": password}
        )
        if not result.get("access_token"):
            raise RuntimeError("가입을 완료하지 못했습니다. 기존 계정은 로그인해 주세요.")
        await self._complete_login(result)
        return "회원가입과 로그인이 완료됐습니다. 닫기를 눌러 주세요."

    async def login(self, email, password):
        if self.access_token:
            raise RuntimeError("이미 로그인되어 있습니다. 먼저 창을 닫아 주세요.")
        result = await request_server(
            "/auth/v1/token?grant_type=password",
            {"email": email.strip().lower(), "password": password},
        )
        await self._complete_login(result)
        return "로그인됐습니다. 계정 기록을 불러왔습니다. 닫기를 눌러 주세요."

    async def logout(self):
        # 저장이 실패하면 로그인 상태를 유지해 다시 시도할 수 있게 합니다.
        if self.records:
            await self.records.flush()
        await self.authorized("/auth/v1/logout?scope=local")
        self.user = self.access_token = self.refresh_token = None
        self.records = None
        self.expires_at = 0


class OnlineRecords:
    def __init__(self, accounts):
        self.accounts = accounts
        self.best = {}
        self.error = ""
        self.status = "서버 기록 불러오는 중"
        self.pending = {}
        self._lock = asyncio.Lock()
        self.task = None

    async def load(self):
        uid = self.accounts.user["id"]
        rows = await self.accounts.authorized(
            "/rest/v1/player_records?user_id=eq." + uid
            + "&select=score,survival,level,kills,stage", method="GET"
        )
        self.best = {k: rows[0][k] for k in FIELDS} if rows else {}
        self.status = "계정별 최고 기록 · 서버 저장"

    def save(self, stats):
        new = [k for k in FIELDS if stats[k] > self.best.get(k, 0)]
        for k in FIELDS:
            self.best[k] = max(stats[k], self.best.get(k, 0))
            self.pending[k] = max(stats[k], self.pending.get(k, 0))
        self.retry()
        return new

    def retry(self):
        if self.task is None or self.task.done():
            self.task = asyncio.create_task(self._background_save())

    async def _background_save(self):
        try:
            await self.flush()
        except Exception:
            # 상세 실패 상태는 flush에서 보존합니다.
            pass

    async def flush(self):
        async with self._lock:
            while self.pending:
                snapshot = dict(self.pending)
                self.error = ""
                self.status = "서버에 기록 저장 중 · 창을 닫지 마세요"
                try:
                    rows = await self.accounts.authorized(
                        "/rest/v1/rpc/save_player_best",
                        {"p_" + k: snapshot[k] for k in FIELDS},
                    )
                    row = rows[0]
                    for k in FIELDS:
                        self.best[k] = max(self.best.get(k, 0), row[k])
                    # 저장 중 새 플레이가 끝났다면 더 높은 기록을 이어서 저장합니다.
                    if self.pending == snapshot:
                        self.pending.clear()
                except Exception:
                    self.error = "저장 실패: 기록 화면에서 저장 재시도를 눌러 주세요."
                    self.status = "아직 서버에 저장되지 않은 기록이 있습니다."
                    raise
            self.error = ""
            self.status = "계정별 최고 기록 · 서버 저장 완료"
