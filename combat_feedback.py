"""공격 구분과 낮은 체력 경고. 전투 판정에는 영향을 주지 않습니다."""
import math
import pygame as pg


class CombatFeedback:
    def __init__(self, width, height):
        self.width = width
        self.height = height
        self.edge = pg.Surface((width, height), pg.SRCALPHA)
        # 중심부를 가리지 않는 부드러운 가장자리 경고
        for inset in range(36):
            alpha = round(80 * (1 - inset / 36) ** 2)
            pg.draw.rect(
                self.edge, (235, 45, 65, alpha),
                (inset, inset, width - inset * 2, height - inset * 2), 1,
            )
        self.label_background = pg.Surface((230, 38), pg.SRCALPHA)
        self.label_background.fill((45, 12, 24, 220))

    def draw_ball(self, app, ball):
        canvas = app.canvas
        x, y = app.screen(ball.p)
        radius = max(2, round(ball.radius))
        speed = math.hypot(ball.v.x, ball.v.y)
        dx = ball.v.x / speed if speed else 1
        dy = ball.v.y / speed if speed else 0

        if ball.kind == "normal":
            # 방향을 나타내는 꼬리만 추가하고 야구공·배트 이미지는 유지합니다.
            tail = (round(x - dx * 14), round(y - dy * 14))
            pg.draw.line(canvas, (65, 170, 185), tail, (x, y), 2)
            if app.g.skills["power"] >= 5:
                app.visuals.draw_bat(canvas, ball, (x, y))
            else:
                app.visuals.draw_baseball(canvas, ball, (x, y))
            return

        if ball.kind == "debt":
            # 빚 탄환: 자홍색 원 + 십자. 경험치 구슬과도 모양으로 구분됩니다.
            pg.draw.circle(canvas, (50, 8, 40), (x, y), radius)
            pg.draw.circle(canvas, (255, 90, 205), (x, y), radius, 2)
            span = max(1, radius - 2)
            pg.draw.line(canvas, (255, 225, 245), (x-span, y), (x+span, y), 1)
            pg.draw.line(canvas, (255, 225, 245), (x, y-span), (x, y+span), 1)
        else:
            # 적 탄환: 주황색 마름모와 밝은 중심
            points = [(x, y-radius), (x+radius, y), (x, y+radius), (x-radius, y)]
            pg.draw.polygon(canvas, (255, 155, 55), points)
            pg.draw.polygon(canvas, (255, 230, 170), points, 1)
            pg.draw.circle(canvas, (65, 25, 12), (x, y), max(1, radius // 3))

    def draw_health_warning(self, app):
        g = app.g
        if g.hp <= 0 or g.max_hp <= 0 or g.hp / g.max_hp > 0.3:
            return
        if g.state not in ("playing", "boss_warning"):
            return
        # 약 2초 주기로 부드럽게 변화하며 빠르게 깜빡이지 않습니다.
        pulse = (math.sin(g.time * math.pi) + 1) / 2
        self.edge.set_alpha(round(140 + 80 * pulse))
        app.canvas.blit(self.edge, (0, 0))
        app.canvas.blit(self.label_background, (self.width // 2 - 115, self.height - 80))
        app.text("! 체력 위험 · 회복이 필요합니다", (self.width // 2, self.height - 61),
                 16, (255, 170, 180), True)
