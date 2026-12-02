import asyncio
import json

from platform import window

# 한글이 깨지지 않도록 JavaScript 코드 전달
def run_js(source):
    encoded = json.dumps(source, ensure_ascii=True)
    return window.eval("eval(" + encoded + ")")


# 입력창 안내 문구 표시
def set_message(value):
    text = json.dumps(str(value), ensure_ascii=True)

    run_js(
        "document.getElementById('account-message').textContent = "
        + text
        + ";"
    )

# 브라우저에 회원가입·로그인 입력창 표시
async def show_account_form(accounts):
    run_js("""
    (() => {
        window.__account_action = null;

        const previous = document.getElementById("account-overlay");
        if (previous) previous.remove();

        const overlay = document.createElement("div");
        overlay.id = "account-overlay";

        overlay.style.cssText = `
            position: fixed;
            inset: 0;
            z-index: 1000000;
            display: flex;
            align-items: center;
            justify-content: center;
            background: rgba(0, 0, 0, 0.75);
            font-family: sans-serif;
        `;

        overlay.innerHTML = `
            <form id="account-form" style="
                width: min(400px, 85vw);
                padding: 28px;
                border-radius: 12px;
                background: #15222f;
                color: white;
            ">
                <h2 style="margin-top: 0;">온라인 계정</h2>

                <label for="account-email">이메일</label>
                <input
                    id="account-email"
                    type="email"
                    autocomplete="email"
                    maxlength="254"
                    required
                    style="
                        display: block;
                        box-sizing: border-box;
                        width: 100%;
                        padding: 12px;
                        margin: 8px 0 20px;
                        font-size: 16px;
                    "
                >

                <label for="account-password">비밀번호</label>
                <input
                    id="account-password"
                    type="password"
                    autocomplete="current-password"
                    maxlength="128"
                    required
                    style="
                        display: block;
                        box-sizing: border-box;
                        width: 100%;
                        padding: 12px;
                        margin: 8px 0 20px;
                        font-size: 16px;
                    "
                >

                <p style="font-size: 14px; color: #bacbd5;">
                    회원가입 비밀번호는 8자 이상 입력하세요.
                </p>

                <div style="display: flex; gap: 10px;">
                    <button type="submit" style="padding: 12px;">
                        로그인
                    </button>

                    <button
                        id="account-signup"
                        type="button"
                        style="padding: 12px;"
                    >
                        회원가입
                    </button>

                    <button
                        id="account-close"
                        type="button"
                        style="padding: 12px;"
                    >
                        닫기
                    </button>
                </div>

                <p
                    id="account-message"
                    role="status"
                    style="line-height: 1.6; color: #ffd28a;"
                ></p>
            </form>
        `;

        document.body.appendChild(overlay);

        const form = document.getElementById("account-form");

        function send(action) {
            if (!form.reportValidity()) return;

            window.__account_action = {
                action: action,
                email: document.getElementById("account-email").value,
                password: document.getElementById("account-password").value
            };

            form.querySelectorAll("button").forEach(button => {
                button.disabled = true;
            });
        }

        form.onsubmit = event => {
            event.preventDefault();
            send("login");
        };

        document.getElementById("account-signup").onclick = () => {
            send("signup");
        };

        document.getElementById("account-close").onclick = () => {
            window.__account_action = {action: "close"};
        };

        // 입력 중 게임의 단축키가 실행되지 않게 처리
        overlay.addEventListener("keydown", event => {
            event.stopPropagation();
        });

        document.getElementById("account-email").focus();
    })();
    """)

    try:
        while True:
            # 사용자가 누른 버튼 확인
            raw = window.eval(
                "JSON.stringify(window.__account_action)"
            )

            if not raw or str(raw) == "null":
                await asyncio.sleep(0.05)
                continue

            event = json.loads(str(raw))
            window.eval("window.__account_action = null;")

            if event["action"] == "close":
                break

            message = window.document.getElementById(
                "account-message"
            )
            set_message("서버에 연결 중입니다.")

            try:
                email = event["email"]
                password = event["password"]

                if event["action"] == "signup":
                    result = await accounts.signup(
                        email,
                        password,
                    )
                else:
                    result = await accounts.login(
                        email,
                        password,
                    )

                set_message(result)

            except Exception as error:
                set_message(error)

            finally:
                # 입력한 비밀번호 제거
                event.clear()

                window.eval("""
                    document.getElementById(
                        "account-password"
                    ).value = "";

                    document.querySelectorAll(
                        "#account-form button"
                    ).forEach(button => {
                        button.disabled = false;
                    });
                """)

    finally:
        # 창을 닫으면 입력창과 임시 정보 제거
        window.eval("""
            document.getElementById("account-overlay")?.remove();
            delete window.__account_action;
        """)