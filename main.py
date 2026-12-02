import argparse
from opening import play_opening
import math
from pathlib import Path
import os
import asyncio
import sys

import pygame as pg

from online import OnlineAccounts

from core import Vec, SKILLS, W, H
from arena import Game, draw_background
from records import GuestRecords, UnconfiguredAccounts
from visuals import BattleVisuals, EnemySkins


# 파일 위치와 화면 색상
ROOT = Path(__file__).resolve().parent

INK = (225, 236, 239)
MUTED = (139, 161, 173)
GOLD = (250, 203, 103)
RED = (255, 104, 119)
TEAL = (89, 224, 188)


# 게임 창과 화면 구성
class App:
    # 창,글꼴,이미지 준비
    def __init__(self, headless=False, data=None):
        if sys.platform == "emscripten":
            os.environ["SDL_EMSCRIPTEN_KEYBOARD_ELEMENT"] = "#canvas"
        pg.display.init()
        pg.font.init()

        # 웹에서는 화면 크기 고정, PC에서는 창 크기 변경 허용
        flags = 0 if sys.platform == "emscripten" else pg.RESIZABLE

        self.window = pg.display.set_mode(
            (W, H),
            flags,
        )
        pg.display.set_caption(
            "게임 이름 미정 | 학교 슈팅 서바이벌"
        )

        self.canvas = pg.Surface((W, H))
        self.clock = pg.time.Clock()

        # 게임에 포함된 한글 글꼴 사용
        font = ROOT / "assets/fonts/NanumGothic-Regular.ttf"

        self.fonts = {
            size: pg.font.Font(str(font), size)
            for size in (16, 18, 20, 24, 28, 36, 48, 72)
        }

        # 플레이어 PNG
        self.sprites = {}

        for path in sorted(
            (ROOT / "assets/player").glob("*.png")
        ):
            sprite = pg.image.load(path).convert_alpha()
            sprite = sprite.subsurface(
                sprite.get_bounding_rect()
            ).copy()

            width = round(
                sprite.get_width() * 68 / sprite.get_height()
            )

            self.sprites[path.stem] = pg.transform.scale(
                sprite,
                (width, 68),
            )

        required = [
            "att1",
            "att2",
            "stop",
            "surprise_stop",
            "surprise_stop2",
            "surprise_up1",
            "surprise_up2",
            "surprise_walk",
            "surprise_walk1",
            "surprise_walk2",
        ]

        missing = [
            name
            for name in required
            if "hero_cut_" + name not in self.sprites
        ]

        if missing:
            raise RuntimeError(
                "플레이어 PNG 누락: " + ", ".join(missing)
            )

        # 교체 가능한 적,배경 이미지
        self.replacements = {}

        for name in (
            "monster",
            "boss",
            "background1",
            "background2",
            "background3",
            "boss_rooftop",
        ):
            path = ROOT / "assets" / f"{name}.png"

            if path.exists():
                self.replacements[name] = (
                    pg.image.load(path).convert_alpha()
                )

        # 배트 스킨,방어막 효과 
        self.visuals = BattleVisuals(ROOT / "assets")
        self.enemy_skins = EnemySkins(ROOT / "assets")
        
        # 기록과 게임 상태
        self.guest_records = GuestRecords(data)
        self.records = self.guest_records
                # 온라인 계정과 입력창 상태
        self.accounts = OnlineAccounts()
        self.account_task = None
        self.logout_task = None
        self.account_message = ""
        self.g = Game()

        self.page = "menu"
        self.esc = False
        self.tab = False
        self.focus_pause = False
        self.running = True

        self.buttons = []
        self.mouse = (0, 0)
        self.fullscreen = False
        self.saved = False
        self.new = []

        self.settings_back = "menu"
        self.volume = [100, 100, 100]

        self.last_move = Vec()
        self.facing = 1
 #__________________________________12/2__________________________________________________ 
     # 계정 입력창 열기
    def open_account_window(self):
        if self.accounts.access_token:
            return
        if sys.platform != "emscripten":
            self.account_message = "브라우저에서 이용해 주세요."
            return

        # 이미 창이 열려 있으면 중복 실행 방지
        if (
            self.account_task is not None
            and not self.account_task.done()
        ):
            return

        self.account_task = asyncio.create_task(
            self.account_window_task()
        )

    # 입력창을 비동기로 실행
    async def account_window_task(self):
        try:
            from account_ui import show_account_form

            self.account_message = ""

            await show_account_form(self.accounts)
            self.records = self.accounts.records or self.guest_records

        except Exception:
            self.account_message = (
                "계정 창을 열지 못했습니다. 브라우저 콘솔을 확인해 주세요."
            )
   #____________________________________________________________________________________         
    def logout_account(self):
        if self.logout_task is None or self.logout_task.done():
            self.logout_task = asyncio.create_task(self.logout_account_task())

    async def logout_account_task(self):
        self.account_message = "기록 저장 후 로그아웃하는 중입니다."
        try:
            await self.accounts.logout()
            self.records = self.guest_records
            self.account_message = "로그아웃됐습니다."
        except Exception:
            self.account_message = "로그아웃 실패: 연결 확인 후 다시 눌러 주세요."

    def retry_online_save(self):
        if self.accounts.records:
            self.accounts.records.retry()

    # 글자 표시
    def text(
        self,
        value,
        position,
        size=24,
        color=INK,
        center=False,
    ):
        image = self.fonts[size].render(
            str(value),
            True,
            color,
        )

        rect = (
            image.get_rect(center=position)
            if center
            else image.get_rect(topleft=position)
        )

        self.canvas.blit(image, rect)

    # 패널 표시
    def panel(self, rect, color=(21, 34, 47)):
        pg.draw.rect(
            self.canvas,
            color,
            rect,
            border_radius=14,
        )
        pg.draw.rect(
            self.canvas,
            (49, 71, 84),
            rect,
            1,
            border_radius=14,
        )

    # 버튼 표시와 클릭 등록
    def button(self, label, rect, action, accent=False):
        rect = pg.Rect(rect)
        hover = rect.collidepoint(self.mouse)

        if hover:
            color = (43, 83, 91)
        elif accent:
            color = (30, 62, 70)
        else:
            color = (27, 42, 57)

        self.panel(rect, color)
        self.text(
            label,
            rect.center,
            24,
            TEAL if accent else INK,
            True,
        )
        self.buttons.append((rect, action))

    # 새 게임 시작
    def start(self):
        if self.logout_task is not None and not self.logout_task.done():
            return
        self.g = Game()
        self.page = "game"

        self.esc = False
        self.tab = False
        self.focus_pause = False

        self.saved = False
        self.new = []

    # 메인 메뉴로 이동
    def to_menu(self):
        if self.page == "game" and not self.saved:
            self.finish_save()

        self.page = "menu"
        self.esc = False

    # 이번 기록 저장
    def finish_save(self):
        self.new = self.records.save(self.g.stats())
        self.saved = True

    # 창 크기에 맞춘 마우스 좌표
    def mouse_coords(self, position):
        window_width, window_height = self.window.get_size()
        scale = min(window_width / W, window_height / H)

        offset_x = (window_width - W * scale) / 2
        offset_y = (window_height - H * scale) / 2

        return (
            (position[0] - offset_x) / scale,
            (position[1] - offset_y) / scale,
        )

    # 전체화면 전환
    def toggle_fullscreen(self):
        self.fullscreen = not self.fullscreen

        if self.fullscreen:
            self.window = pg.display.set_mode(
                (0, 0),
                pg.FULLSCREEN,
            )
        else:
            self.window = pg.display.set_mode(
                (W, H),
                pg.RESIZABLE,
            )

    # 키보드,마우스,창 이벤트
    def events(self):
        for event in pg.event.get():
            if event.type == pg.QUIT:
                if self.page == "game" and not self.saved:
                    self.finish_save()

                self.running = False

            elif event.type == pg.WINDOWFOCUSLOST:
                self.tab = False

                if self.page == "game":
                    self.focus_pause = True

            elif event.type == pg.WINDOWFOCUSGAINED:
                self.focus_pause = False
                self.tab = False

            elif event.type == pg.KEYDOWN:
                if (
                    event.key == pg.K_TAB
                    and self.page == "game"
                ):
                    self.tab = True

                elif event.key == pg.K_ESCAPE:
                    if self.page == "settings":
                        self.page = self.settings_back
                    elif self.page == "game":
                        self.esc = not self.esc
                    else:
                        self.page = "menu"

                elif event.key == pg.K_F11:
                    self.toggle_fullscreen()

                elif (
                    self.page == "game"
                    and not (
                        self.tab
                        or self.esc
                        or self.focus_pause
                    )
                    and self.g.choices
                    and event.key in (
                        pg.K_1,
                        pg.K_2,
                        pg.K_3,
                    )
                ):
                    self.g.choose(event.key - pg.K_1)

                elif (
                    event.key == pg.K_RETURN
                    and self.page == "menu"
                ):
                    self.start()

            elif (
                event.type == pg.KEYUP
                and event.key == pg.K_TAB
            ):
                self.tab = False

            elif (
                event.type == pg.MOUSEBUTTONDOWN
                and event.button == 1
            ):
                position = self.mouse_coords(event.pos)

                for rect, action in reversed(self.buttons):
                    if rect.collidepoint(position):
                        action()
                        break

    # 이동,조준,전투 갱신
    def update(self, dt):
        if (
            self.page != "game"
            or self.esc
            or self.tab
            or self.focus_pause
        ):
            return

        keys = pg.key.get_pressed()

        move = Vec(
            int(keys[pg.K_d]) - int(keys[pg.K_a]),
            int(keys[pg.K_s]) - int(keys[pg.K_w]),
        )
        self.last_move = move

        # 실제 플레이어 화면 위치를 기준으로 조준
        player_x, player_y = self.screen(self.g.p)

        aim = Vec(
            self.mouse[0] - player_x,
            self.mouse[1] - player_y,
        )

        if aim.x:
            self.facing = 1 if aim.x >= 0 else -1

        self.g.tick(
            dt,
            move,
            aim,
            pg.mouse.get_pressed()[0],
        )

        if (
            self.g.state in ("over", "clear")
            and not self.saved
        ):
            self.finish_save()

        # 월드 좌표를 카메라 기준 화면 좌표로 변환
    def screen(self, position):
        camera = self.g.camera

        return (
            round(position.x - camera.x + W / 2),
            round(position.y - camera.y + H / 2),
        )

        # 맵·캐릭터·전투 정보 표시
    def draw_world(self):
        g = self.g
        canvas = self.canvas

        # 카메라 이동을 반영한 플레이어 화면 위치
        player_x, player_y = self.screen(g.p)

        # 일반 청크 또는 보스전 옥상
        draw_background(self)

        # 구급상자
        for medkit in g.medkits:
            if not medkit.available:
                continue

            x, y = self.screen(medkit.p)

            pg.draw.rect(
                canvas,
                (227, 238, 229),
                (x - 12, y - 12, 24, 24),
                border_radius=4,
            )
            pg.draw.rect(
                canvas,
                (209, 80, 93),
                (x - 3, y - 8, 6, 16),
            )
            pg.draw.rect(
                canvas,
                (209, 80, 93),
                (x - 8, y - 3, 16, 6),
            )

        # 경험치 구슬
        for orb in g.orbs:
            if orb.xp < 20:
                color = TEAL
            elif orb.xp < 50:
                color = (99, 170, 255)
            elif orb.xp < 100:
                color = (185, 126, 251)
            else:
                color = GOLD

            pg.draw.circle(
                canvas,
                color,
                self.screen(orb.p),
                orb.radius,
            )
            pg.draw.circle(
                canvas,
                (222, 255, 241),
                self.screen(orb.p),
                2,
            )

                # 스테이지별 몬스터와 최종 보스 표시
        for enemy in g.enemies:
            if enemy.hp <= 0:
                continue

            position = self.screen(enemy.p)

            self.enemy_skins.draw(
                canvas,
                enemy,
                position,
                g.stage,
                g.time,
            )

            # 보스 돌진 조준선
            if enemy.boss and g.boss_mode == "aim":
                pg.draw.line(
                    canvas,
                    RED,
                    position,
                    self.screen(g.p),
                    4,
                )

                pg.draw.circle(
                    canvas,
                    RED,
                    position,
                    44,
                    3,
                )

        # 공격력 Lv.5부터 일반 공격을 배트로 표시
        # 공격력 Lv.0~4는 야구공, Lv.5는 배트
        for ball in g.balls:
            position = self.screen(ball.p)

            if ball.kind == "normal":
                # 공격력 최대 강화: 배트 이미지
                if g.skills["power"] >= 5:
                    self.visuals.draw_bat(
                        canvas,
                        ball,
                        position,
                    )

                # 최대 강화 전: 야구공 이미지
                else:
                    self.visuals.draw_baseball(
                        canvas,
                        ball,
                        position,
                    )

            else:
                # 회귀·보스 탄환은 기존 모양 유지
                color = (
                    RED
                    if ball.kind == "debt"
                    else (232, 158, 247)
                )

                pg.draw.circle(
                    canvas,
                    color,
                    position,
                    int(ball.radius),
                )
                pg.draw.circle(
                    canvas,
                    (160, 74, 84),
                    position,
                    int(ball.radius),
                    1,
                )





        # 회전 공격체
        for position in g.orbit_positions():
            pg.draw.circle(
                canvas,
                GOLD,
                self.screen(position),
                5 + 3 * g.skills["orbit"],
            )

        # 폭발·연쇄 효과
        for kind, start, end, radius, remaining in g.effects:
            if kind == "blast":
                pg.draw.circle(
                    canvas,
                    GOLD,
                    self.screen(start),
                    int(radius),
                    3,
                )
            else:
                pg.draw.line(
                    canvas,
                    (123, 220, 255),
                    self.screen(start),
                    self.screen(end),
                    3,
                )

        # 플레이어 애니메이션 선택
        # 캐릭터가 움직이는지 확인
        moving = self.last_move.length() > 0

        # 애니메이션에 사용할 번호
        frame = int(g.time * 8)

        # 마우스 왼쪽 버튼을 누르면 공격 이미지
        if pg.mouse.get_pressed()[0] and not g.paused:
            if frame % 2 == 0:
                key = "att1"
            else:
                key = "att2"

        # W: 위쪽 이동
        elif moving and self.last_move.y < 0:
            if frame % 2 == 0:
                key = "surprise_up1"
            else:
                key = "surprise_up2"

        # S: 아래쪽 이동
        elif moving and self.last_move.y > 0:
            if frame % 2 == 0:
                key = "surprise_stop"
            else:
                key = "surprise_stop2"

        # A: 왼쪽 이동
        elif moving and self.last_move.x < 0:
            key = "surprise_walk"

        # D: 오른쪽 이동
        elif moving and self.last_move.x > 0:
            if frame % 2 == 0:
                key = "surprise_walk1"
            else:
                key = "surprise_walk2"

        # 움직이지 않을 때
        else:
            key = "stop"

        # 선택한 이미지 가져오기
        sprite = self.sprites["hero_cut_" + key]

        pg.draw.ellipse(
            canvas,
            (19, 30, 36),
            (player_x - 19, player_y + 16, 38, 11),
        )

        # 플레이어 피격 색상과 무적 점멸
        sprite = sprite.copy()

        if g.time < g.player_hit_until:
            tint = pg.Surface(
                sprite.get_size(),
                pg.SRCALPHA,
            )
            tint.fill((255, 65, 85, 0))

            sprite.blit(
                tint,
                (0, 0),
                special_flags=pg.BLEND_RGBA_ADD,
            )

        elif g.invuln > 0 and int(g.time * 20) % 2:
            sprite.set_alpha(110)

        canvas.blit(
            sprite,
            sprite.get_rect(midbottom=(player_x, player_y + 27)),
        )

        # 플레이어 바로 위 작은 체력바
        bar = pg.Rect(player_x - 32,
            player_y - 55,
            64,
            7,)
        hp_ratio = max(0, min(1, g.hp / g.max_hp))

        pg.draw.rect(
            canvas,
            (15, 22, 31),
            bar.inflate(4, 4),
            border_radius=4,
        )
        pg.draw.rect(
            canvas,
            (74, 42, 53),
            bar,
            border_radius=3,
        )

        if hp_ratio > 0:
            fill = pg.Rect(
                bar.x,
                bar.y,
                max(1, round(bar.width * hp_ratio)),
                bar.height,
            )

            pg.draw.rect(
                canvas,
                TEAL if hp_ratio > 0.3 else RED,
                fill,
                border_radius=3,
            )

        # 방어막과 흡수 범위
        # 방어막 생성 효과
        self.visuals.draw_shield(
            canvas,
            g,
            (player_x, player_y),
        )

        if g.skills["absorb"]:
            radius = (
                120
                if g.skills["absorb"] == 5
                and g.skills["regen"]
                else 60
            )

            pg.draw.circle(
                canvas,
                (87, 161, 157),
                (player_x, player_y),
                radius,
                1,
            )

        # 피해 숫자와 파편
        self.draw_hit_effects()

        # 마우스 조준점
        mouse_x, mouse_y = self.mouse

        pg.draw.circle(
            canvas,
            INK,
            (round(mouse_x), round(mouse_y)),
            10,
            1,
        )
        pg.draw.line(
            canvas,
            INK,
            (mouse_x - 16, mouse_y),
            (mouse_x - 6, mouse_y),
        )
        pg.draw.line(
            canvas,
            INK,
            (mouse_x + 6, mouse_y),
            (mouse_x + 16, mouse_y),
        )

        # 상단 경험치·스테이지·시간·점수
        self.panel(
            (20, 18, 1240, 76),
            (17, 29, 40),
        )

        self.text(
            f"XP  {g.xp} / {g.need}   Lv.{g.level}",
            (40, 27),
            20,
            TEAL,
        )
        pg.draw.rect(
            canvas,
            (41, 62, 69),
            (40, 57, 360, 9),
            border_radius=4,
        )
        pg.draw.rect(
            canvas,
            TEAL,
            (40, 57, int(360 * g.xp / g.need), 9),
            border_radius=4,
        )

        self.text(
            f"STAGE  {g.stage}",
            (640, 31),
            24,
            INK,
            True,
        )
        self.text(
            f"{int(g.stage_time):03d}s",
            (818, 31),
            24,
            GOLD,
        )
        self.text(
            f"SCORE  {g.score:06d}",
            (1000, 31),
            24,
        )
        self.text(
            "WASD 이동   /   마우스 발사   /   TAB 스킬   /   ESC 메뉴",
            (28, 685),
            16,
            MUTED,
        )

        # 보스 체력과 러시 안내
        boss = next(
            (
                enemy
                for enemy in g.enemies
                if enemy.boss
            ),
            None,
        )

        if boss:
            self.text(
                "FINAL EXAM",
                (640, 116),
                20,
                RED,
                True,
            )
            pg.draw.rect(
                canvas,
                (73, 44, 62),
                (390, 137, 500, 10),
            )
            pg.draw.rect(
                canvas,
                RED,
                (
                    390,
                    137,
                    max(0, int(500 * boss.hp / 12000)),
                    10,
                ),
            )

        elif g.stage == 3 and (
            50 <= g.stage_time < 60
            or 100 <= g.stage_time < 120
        ):
            self.text(
                "MONSTER RUSH",
                (640, 126),
                28,
                GOLD,
                True,
            )

        # 회귀 경고
        if g.debt_phase == "warning":
            count = min(25, math.ceil(g.shots * 0.5))

            self.text(
                f"공격이 되돌아 옵니다  ·  {count}발",
                (640, 190),
                28,
                RED,
                True,
            )
            pg.draw.rect(
                canvas,
                RED,
                (4, 4, W - 8, H - 8),
                4,
            )

    # 피격 파편과 떠오르는 피해 숫자
    def draw_hit_effects(self):
        for position, damage, player, born in self.g.hit_effects:
            age = self.g.time - born

            if age < 0 or age >= 0.6:
                continue

            x, y = self.screen(position)
            color = RED if player else GOLD

            # 피격 파편
            if age < 0.2:
                distance = 8 + age * 100

                for index in range(6):
                    angle = index * math.tau / 6
                    end = (
                        round(x + math.cos(angle) * distance),
                        round(y + math.sin(angle) * distance),
                    )

                    pg.draw.line(
                        self.canvas,
                        color,
                        (x, y),
                        end,
                        2,
                    )

            # 피해 숫자
            offset = 70 if player else 28

            label = self.fonts[20].render(
                f"-{damage:g}",
                True,
                color,
            )
            label.set_alpha(
                round(255 * (1 - age / 0.6))
            )

            self.canvas.blit(
                label,
                label.get_rect(
                    center=(
                        x,
                        round(y - offset - age * 45),
                    )
                ),
            )

    # 배경 어둡게 표시
    def dim(self):
        shade = pg.Surface((W, H), pg.SRCALPHA)
        shade.fill((5, 12, 23, 205))
        self.canvas.blit(shade, (0, 0))

    # 설정 화면
    def settings(self):
        self.panel((300, 100, 680, 520))
        self.text(
            "설정",
            (640, 150),
            36,
            INK,
            True,
        )

        labels = (
            "전체 음량",
            "효과음 음량",
            "배경음악 음량",
        )

        for index, label in enumerate(labels):
            y = 220 + index * 65

            self.text(
                f"{label}   {self.volume[index]}%",
                (350, y),
                24,
            )
            self.button(
                "−",
                (745, y - 5, 60, 42),
                lambda i=index: self.change_volume(i, -10),
            )
            self.button(
                "+",
                (825, y - 5, 60, 42),
                lambda i=index: self.change_volume(i, 10),
            )

        self.text(
            "음원 미포함: 음량은 현재 소리에 영향을 주지 않습니다.",
            (350, 426),
            18,
            MUTED,
        )
        self.button(
            "전체화면 전환 (F11)",
            (350, 475, 580, 50),
            self.toggle_fullscreen,
        )
        self.button(
            "돌아가기",
            (350, 545, 580, 50),
            lambda: setattr(
                self,
                "page",
                self.settings_back,
            ),
        )

    # 음량 설정값 변경
    def change_volume(self, index, amount):
        self.volume[index] = max(
            0,
            min(100, self.volume[index] + amount),
        )

    # 설정 메뉴 열기
    def open_settings(self):
        self.settings_back = self.page
        self.page = "settings"

    # 일시정지 해제
    def resume(self):
        self.esc = False
        self.focus_pause = False

    # 기록 항목 표시
    def draw_stats(self, stats, y=270):
        labels = {
            "score": "점수",
            "survival": "생존 시간 (초)",
            "level": "도달 레벨",
            "kills": "처치 수",
            "stage": "도달 스테이지",
        }

        for index, (key, label) in enumerate(labels.items()):
            self.text(
                label,
                (410, y + index * 43),
                24,
                MUTED,
            )
            self.text(
                str(stats.get(key, 0)),
                (780, y + index * 43),
                24,
                GOLD if key in self.new else INK,
            )

    # 현재 화면 표시
    def draw(self):
        self.buttons = []
        self.mouse = self.mouse_coords(
            pg.mouse.get_pos()
        )

        show_world = (
            self.page == "game"
            or (
                self.page == "settings"
                and self.settings_back == "game"
            )
        )

        if show_world:
            self.draw_world()

        else:
            self.canvas.fill((13, 24, 36))

            for x in range(-200, 1500, 100):
                pg.draw.line(
                    self.canvas,
                    (23, 39, 52),
                    (x, 0),
                    (x + 400, 720),
                    1,
                )

        # 메인 메뉴
        if self.page == "menu":
            self.text(
                "게임 이름 미정",
                (640, 140),
                72,
                INK,
                True,
            )
            self.text(
                "문구 추천.",
                (640, 209),
                24,
                GOLD,
                True,
            )
            self.text(
                "학교 테마 슈팅 게임",
                (640, 249),
                20,
                MUTED,
                True,
            )

            menu_items = [
                ("게임 시작" if self.accounts.access_token else "게스트로 게임 시작", self.start),
                (
                    "내 계정 기록" if self.accounts.access_token else "이 기기의 기록",
                    lambda: setattr(self, "page", "records"),
                ),
                ("설정", self.open_settings),
                (
                    "계정 · 온라인 상태",
                    lambda: setattr(self, "page", "account"),
                ),
                (
                    "종료",
                    lambda: setattr(self, "running", False),
                ),
            ]

            for index, (label, action) in enumerate(menu_items):
                self.button(
                    label,
                    (440, 302 + index * 64, 400, 50),
                    action,
                    index == 0,
                )

            self.text(
                (self.accounts.records.status if self.accounts.records else "게스트 · 이 기기의 기록"),
                (640, 668),
                18,
                MUTED,
                True,
            )

        # 게스트 기록
        elif self.page == "records":
            self.panel((300, 100, 680, 530))
            self.text(
                "내 계정 최고 기록" if self.accounts.access_token else "게스트 최고 기록",
                (640, 155),
                36,
                INK,
                True,
            )
            self.draw_stats(self.records.best, 230)
            self.text(
                (self.accounts.records.status if self.accounts.records else "이 기기에만 저장 · 다른 기기와 동기화되지 않음"),
                (640, 490),
                18,
                MUTED,
                True,
            )

            if self.records.error:
                self.text(
                    self.records.error,
                    (640, 525),
                    18,
                    RED,
                    True,
                )

            if self.accounts.records and self.accounts.records.error:
                self.button("저장 재시도", (440, 430, 400, 44), self.retry_online_save)

            self.button(
                "메인 메뉴",
                (440, 558, 400, 48),
                self.to_menu,
            )

        # 온라인 계정 상태
        elif self.page == "account":
            self.panel((240, 120, 800, 500))

            self.text(
                "온라인 계정",
                (640, 180),
                36,
                GOLD,
                True,
            )

            if self.accounts.access_token:
                email = self.accounts.user.get("email", "")

                self.text(
                    "로그인되었습니다.",
                    (640, 250),
                    24,
                    TEAL,
                    True,
                )

                self.text(
                    email,
                    (640, 292),
                    20,
                    INK,
                    True,
                )

            else:
                self.text(
                    "이메일과 비밀번호로 로그인해 주세요.",
                    (640, 260),
                    24,
                    INK,
                    True,
                )

            self.text(
                self.account_message,
                (640, 340),
                18,
                GOLD,
                True,
            )

            self.button(
                "로그아웃" if self.accounts.access_token else "로그인 / 회원가입",
                (440, 400, 400, 50),
                self.logout_account if self.accounts.access_token else self.open_account_window,
            )

            self.button(
                "돌아가기",
                (440, 480, 400, 50),
                self.to_menu,
            )

        # 설정
        elif self.page == "settings":
            self.dim()
            self.settings()

        # 게임 진행 화면
        elif self.page == "game":
            g = self.g

            # 게임 오버와 최종 결과
            if g.state in ("over", "clear"):
                self.dim()
                self.panel((300, 100, 680, 540))

                self.text(
                    "GAME CLEAR!"
                    if g.state == "clear"
                    else "GAME OVER",
                    (640, 166),
                    48,
                    TEAL if g.state == "clear" else RED,
                    True,
                )

                record_names = {
                    "score": "점수",
                    "survival": "생존",
                    "level": "레벨",
                    "kills": "처치",
                    "stage": "스테이지",
                }

                message = (
                    "신기록: "
                    + ", ".join(
                        record_names[key]
                        for key in self.new
                    )
                    if self.new
                    else "이번 플레이 기록"
                )

                self.text(
                    message,
                    (640, 225),
                    18,
                    GOLD,
                    True,
                )
                self.draw_stats(g.stats())

                if self.records.error:
                    self.text(
                        self.records.error,
                        (640, 503),
                        18,
                        RED,
                        True,
                    )

                self.button(
                    "다시 시작",
                    (340, 555, 280, 52),
                    self.start,
                    True,
                )
                self.button(
                    "메인 메뉴",
                    (660, 555, 280, 52),
                    self.to_menu,
                )

            # ESC 일시정지 메뉴
            elif self.esc or self.focus_pause:
                self.dim()
                self.panel((390, 190, 500, 350))

                self.text(
                    "일시정지",
                    (640, 245),
                    36,
                    INK,
                    True,
                )
                self.button(
                    "계속하기",
                    (440, 300, 400, 52),
                    self.resume,
                    True,
                )
                self.button(
                    "설정",
                    (440, 370, 400, 52),
                    self.open_settings,
                )
                self.button(
                    "메인 메뉴로",
                    (440, 440, 400, 52),
                    self.to_menu,
                )

            # TAB 스킬 정보
            elif self.tab:
                self.dim()
                self.panel((100, 90, 1080, 545))

                self.text(
                    "스킬 정보 · TAB을 놓으면 닫힘",
                    (640, 130),
                    28,
                    INK,
                    True,
                )

                for index, (key, info) in enumerate(SKILLS.items()):
                    name, description = info
                    column = index // 9
                    row = index % 9

                    x = 145 + column * 535
                    y = 182 + row * 44

                    self.text(
                        f"{name}  {g.skills[key]} / 5",
                        (x, y),
                        20,
                        TEAL if g.skills[key] else MUTED,
                    )

                self.text(
                    "조합: 폭발5+연쇄  /  흡수5+재생  /  관통5+크기",
                    (640, 603),
                    20,
                    GOLD,
                    True,
                )

            # 레벨업 선택
            elif g.choices:
                self.dim()

                self.text(
                    f"LEVEL {g.level}  ·  강화 선택",
                    (640, 205),
                    36,
                    TEAL,
                    True,
                )
                self.text(
                    "전투 일시정지 · 1 / 2 / 3 또는 클릭",
                    (640, 254),
                    20,
                    MUTED,
                    True,
                )

                for index, key in enumerate(g.choices):
                    x = 105 + index * 365

                    self.panel((x, 310, 340, 230))
                    self.text(
                        SKILLS[key][0],
                        (x + 170, 355),
                        28,
                        INK,
                        True,
                    )
                    self.text(
                        f"Lv.{g.skills[key]} → Lv.{g.skills[key] + 1}",
                        (x + 170, 398),
                        24,
                        GOLD,
                        True,
                    )
                    self.text(
                        SKILLS[key][1],
                        (x + 170, 440),
                        16,
                        MUTED,
                        True,
                    )
                    self.button(
                        f"{index + 1}  선택",
                        (x + 30, 475, 280, 45),
                        lambda i=index: g.choose(i),
                        True,
                    )

            # 스테이지 클리어
            elif g.state == "stage_clear":
                self.dim()
                self.panel((320, 150, 640, 440))

                self.text(
                    f"STAGE {g.stage} CLEAR!",
                    (640, 205),
                    36,
                    TEAL,
                    True,
                )

                stage_score = g.score - g.stage_start_score
                stage_kills = g.kills - g.stage_start_kills

                self.text(
                    f"구간 점수 {stage_score}   /   처치 {stage_kills}",
                    (640, 290),
                    24,
                    INK,
                    True,
                )
                self.text(
                    f"생존 {int(g.stage_time)}초   /   Lv.{g.level}   /   XP {g.xp}",
                    (640, 335),
                    24,
                    INK,
                    True,
                )
                self.text(
                    "다음 스테이지: HP 완전 회복 · 레벨과 스킬 유지",
                    (640, 398),
                    20,
                    MUTED,
                    True,
                )
                self.button(
                    "NEXT STAGE",
                    (440, 470, 400, 60),
                    g.next_stage,
                    True,
                )

            # 보스 등장 경고
            elif g.state == "boss_warning":
                self.dim()
                self.text(
                    "WARNING  /  FINAL EXAM",
                    (640, 340),
                    48,
                    RED,
                    True,
                )

            # 승리 연출
            elif g.state == "victory":
                self.dim()
                self.text(
                    "GAME CLEAR!"
                    if g.victory <= 3
                    else "FINAL EXAM PASSED",
                    (640, 340),
                    72,
                    GOLD,
                    True,
                )

        # 화면 비율 유지
        window_width, window_height = self.window.get_size()
        scale = min(window_width / W, window_height / H)

        size = (
            int(W * scale),
            int(H * scale),
        )

        self.window.fill((0, 0, 0))
        self.window.blit(
            pg.transform.smoothscale(self.canvas, size),
            (
                (window_width - size[0]) // 2,
                (window_height - size[1]) // 2,
            ),
        )

        pg.display.flip()

    # 브라우저에서도 동작하는 게임 반복문
    async def run(self, frames=0, screenshot=None):
        count = 0

        while self.running:
            dt = min(
                self.clock.tick(60) / 1000,
                0.05,
            )

            self.events()
            self.update(dt)
            self.draw()

            count += 1

            if frames and count >= frames:
                break

            # 브라우저에 처리 시간 제공
            await asyncio.sleep(0)

        if not frames and self.page == "game" and not self.saved:
            self.finish_save()
        if self.accounts.records:
            try:
                await self.accounts.records.flush()
            except Exception:
                self.running = True
                self.page = "records"
                await self.run(frames=frames, screenshot=screenshot)
                return

        if screenshot:
            pg.image.save(self.canvas, screenshot)

        pg.quit()

        pg.quit()


# 게임 실행 준비
async def main():
    # 웹에서는 PC용 오프닝을 건너뛰고 메뉴 실행
    if sys.platform == "emscripten":
        from platform import window

        app = App()

        # 16:9 비율 유지, 원본 크기보다 과도하게 확대하지 않기
        window.eval("""
            (() => {
                const style = document.createElement("style");

                style.textContent = `
                    html, body {
                        margin: 0 !important;
                        overflow: hidden !important;
                        background: #0d1824 !important;
                    }

                    #canvas {
                        position: fixed !important;
                        left: 50% !important;
                        top: 50% !important;
                        right: auto !important;
                        bottom: auto !important;
                        transform: translate(-50%, -50%) !important;

                        width: min(100vw, 177.777778vh, 1280px) !important;
                        height: min(100vh, 56.25vw, 720px) !important;

                        margin: 0 !important;
                        padding: 0 !important;
                        border: none !important;
                        image-rendering: auto !important;
                    }
                `;

                document.head.appendChild(style);
            })();
        """)

        await app.run()
        return

    # PC 실행 옵션
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--smoke",
        type=int,
        default=0,
        metavar="FRAMES",
    )

    parser.add_argument("--screenshot")
    parser.add_argument("--play", action="store_true")
    parser.add_argument("--skip-intro", action="store_true")

    args = parser.parse_args()

    intro_finished = False

    if not args.skip_intro and not args.smoke:
        if not play_opening():
            return

        intro_finished = True

    app = App()

    if args.play or intro_finished:
        app.start()

    await app.run(args.smoke, args.screenshot)


# 게임 실행 시작점
if __name__ == "__main__":
    asyncio.run(main())