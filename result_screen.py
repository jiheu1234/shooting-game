"""최종 결과와 이전 최고 기록 비교 표시."""
from core import SKILLS

INK = (225, 236, 239)
MUTED = (145, 165, 180)
TEAL = (89, 224, 188)
GOLD = (255, 210, 105)
RED = (255, 125, 145)


def format_stat(key, value):
    if key == "survival":
        return f"{value:,.1f}초"
    return f"{int(value):,}"


def difference(key, current, previous):
    delta = current - previous
    if abs(delta) < (0.05 if key == "survival" else 0.5):
        return "동일", MUTED
    sign = "+" if delta > 0 else "-"
    return sign + format_stat(key, abs(delta)), TEAL if delta > 0 else MUTED


def draw_result(app):
    g = app.g
    stats = g.stats()
    previous = getattr(app, "previous_best", {})
    clear = g.state == "clear"
    app.dim()
    app.panel((80, 60, 1120, 600))
    app.text("최종 보스 격파!" if clear else "이번 도전 종료", (640, 106),
             36, TEAL if clear else INK, True)
    cause = "모든 스테이지를 완료했습니다." if clear else "사망 원인: " + getattr(g, "death_cause", "확인할 수 없음")
    app.text(cause, (640, 153), 20, TEAL if clear else RED, True)
    owner = "계정 최고 기록과 비교" if app.accounts.access_token else "게스트 최고 기록과 비교"
    app.text(owner, (125, 205), 20, INK)
    app.text("항목", (125, 245), 16, MUTED)
    app.text("이번 기록", (255, 245), 16, MUTED)
    app.text("이전 최고", (380, 245), 16, MUTED)
    app.text("차이", (510, 245), 16, MUTED)
    labels = {"score": "점수", "survival": "생존 시간", "level": "도달 레벨", "kills": "처치 수", "stage": "도달 스테이지"}
    for i, (key, label) in enumerate(labels.items()):
        y = 285 + i * 42
        app.text(label, (125, y), 18, MUTED)
        app.text(format_stat(key, stats[key]), (255, y), 18, INK)
        if key in previous:
            app.text(format_stat(key, previous[key]), (380, y), 18, MUTED)
            text, color = difference(key, stats[key], previous[key])
        else:
            app.text("-", (380, y), 18, MUTED)
            text, color = "첫 기록", GOLD
        app.text(text, (510, y), 18, color)

    selected = [(key, level) for key, level in g.skills.items() if level > 0]
    selected.sort(key=lambda item: -item[1])
    app.text(f"이번 강화 · {len(selected)}종 / {sum(v for _, v in selected)}회", (690, 205), 20, INK)
    if not selected:
        app.text("선택한 강화가 없습니다.", (690, 260), 18, MUTED)
    for i, (key, level) in enumerate(selected):
        column, row = divmod(i, 9)
        app.text(f"{SKILLS[key][0]}  {level}/5", (690 + column * 240, 253 + row * 27),
                 16, GOLD if level == 5 else TEAL)

    improved = [labels[key] for key in labels if key in previous and stats[key] > previous[key]]
    headline = "첫 기록을 남겼습니다." if not previous else (
        "최고 기록 갱신: " + ", ".join(improved) if improved else "최고 기록은 그대로 유지됩니다."
    )
    app.text(headline, (640, 515), 18, GOLD, True)
    backend = app.records
    error = backend.error
    status = error or (getattr(backend, "status", "") if app.accounts.access_token else "게스트 기록 · 이 기기에 저장")
    app.text(status, (640, 549), 16, RED if error else MUTED, True)
    if error and app.accounts.records:
        app.button("다시 시작", (125, 590, 310, 46), app.start, True)
        app.button("저장 재시도", (485, 590, 310, 46), app.retry_online_save)
        app.button("메인 메뉴", (845, 590, 310, 46), app.to_menu)
    else:
        app.button("다시 시작", (310, 590, 310, 46), app.start, True)
        app.button("메인 메뉴", (660, 590, 310, 46), app.to_menu)
