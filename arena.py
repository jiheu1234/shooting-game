"""무한 청크 배경과 옥상 보스전."""

import math

import pygame as pg

from core import Game as BaseGame, Vec, W, H


class Game(BaseGame):
    # 기존 게임에 옥상 상태 추가
    def __init__(self, seed=None):
        super().__init__(seed)

        self.roof_origin = None
        self.roof_width = 1920
        self.roof_height = 1080

    # 카메라 위치
    @property
    def camera(self):
        # 일반 전투는 플레이어 중앙 고정
        if self.roof_origin is None:
            return self.p

        # 옥상에서는 맵 끝에서 카메라 정지
        origin = self.roof_origin

        camera_x = max(
            origin.x + W / 2,
            min(
                origin.x + self.roof_width - W / 2,
                self.p.x,
            ),
        )

        camera_y = max(
            origin.y + H / 2,
            min(
                origin.y + self.roof_height - H / 2,
                self.p.y,
            ),
        )

        return Vec(camera_x, camera_y)

    # 보스전 옥상 위치 준비
    def enter_rooftop(self):
        if self.roof_origin is not None:
            return

        self.roof_origin = self.p - Vec(
            self.roof_width / 2,
            self.roof_height / 2,
        )

    # 난간 안쪽 이동 가능 범위
    def roof_limits(self):
        origin = self.roof_origin

        return (
            origin.x + 220,
            origin.y + 340,
            origin.x + self.roof_width - 220,
            origin.y + self.roof_height - 180,
        )

    # 옥상 밖으로 나가지 못하게 위치 제한
    def keep_inside(self, position, radius):
        if self.roof_origin is None:
            return position

        left, top, right, bottom = self.roof_limits()

        position = Vec(
            max(
                left + radius,
                min(right - radius, position.x),
            ),
            max(
                top + radius,
                min(bottom - radius, position.y),
            ),
        )

        # 우측 하단의 큰 옥상 설비 충돌
        origin = self.roof_origin

        block_left = origin.x + 1560 - radius
        block_top = origin.y + 800 - radius
        block_right = origin.x + 1870 + radius
        block_bottom = origin.y + 1050 + radius

        inside_block = (
            block_left < position.x < block_right
            and block_top < position.y < block_bottom
        )

        if inside_block:
            candidates = [
                Vec(block_left, position.y),
                Vec(block_right, position.y),
                Vec(position.x, block_top),
                Vec(position.x, block_bottom),
            ]

            candidates = [
                point
                for point in candidates
                if left + radius <= point.x <= right - radius
                and top + radius <= point.y <= bottom - radius
            ]

            if candidates:
                position = min(
                    candidates,
                    key=lambda point: (
                        point - position
                    ).length(),
                )

        return position

    # 보스전 회귀 탄환 생성 위치
    def edge(self):
        if self.roof_origin is None:
            return super().edge()

        left, top, right, bottom = self.roof_limits()
        side = self.rng.randrange(4)

        if side == 0:
            return Vec(
                self.rng.uniform(left, right),
                top,
            )

        if side == 1:
            return Vec(
                self.rng.uniform(left, right),
                bottom,
            )

        if side == 2:
            return Vec(
                left,
                self.rng.uniform(top, bottom),
            )

        return Vec(
            right,
            self.rng.uniform(top, bottom),
        )

    # 기존 수치로 생성하고 보스 등장 위치만 변경
    def spawn(self, boss=False):
        super().spawn(boss)

        if boss and self.roof_origin is not None:
            enemy = self.enemies[-1]

            enemy.p = self.keep_inside(
                self.roof_origin + Vec(1440, 380),
                enemy.radius,
            )

    # 발사 전 플레이어 위치 보정
    def shoot(self, aim):
        self.p = self.keep_inside(self.p, 12)
        super().shoot(aim)

    # 보스도 옥상 밖으로 이동 불가
    def update_boss(self, enemy, dt):
        super().update_boss(enemy, dt)

        limited = self.keep_inside(
            enemy.p,
            enemy.radius,
        )

        blocked = (
            limited - enemy.p
        ).length() > 0.001

        enemy.p = limited

        # 경계에 닿은 돌진은 종료
        if blocked and self.boss_mode == "dash":
            self.boss_mode = "chase"
            self.dash_cd = 6

    # 강화 선택을 마치면 옥상 준비
    def choose(self, index):
        super().choose(index)

        if self.state == "boss_warning":
            self.enter_rooftop()

    # 이동과 넉백 후 경계 보정
    def tick(
        self,
        dt,
        move=Vec(),
        aim=Vec(1, 0),
        fire=False,
    ):
        if self.state == "boss_warning":
            self.enter_rooftop()

        super().tick(dt, move, aim, fire)

        if self.state == "boss_warning":
            self.enter_rooftop()

        if self.roof_origin is not None:
            self.p = self.keep_inside(self.p, 12)


# 무한 청크 또는 보스전 옥상 표시
def draw_background(app):
    game = app.g
    canvas = app.canvas

    canvas.fill((14, 20, 36))

    # 크기를 바꾼 이미지는 재사용
    if not hasattr(app, "floor_cache"):
        app.floor_cache = {}

    # 보스전: 옥상 한 장만 배치
    if game.roof_origin is not None:
        key = "boss_rooftop"

        if key not in app.replacements:
            raise RuntimeError(
                "assets/boss_rooftop.png 이미지가 필요합니다."
            )

        if key not in app.floor_cache:
            app.floor_cache[key] = pg.transform.scale(
                app.replacements[key],
                (
                    game.roof_width,
                    game.roof_height,
                ),
            )

        canvas.blit(
            app.floor_cache[key],
            app.screen(game.roof_origin),
        )

        return

    # 일반 전투: 화면 주변 청크만 표시
    name = "background" + str(game.stage)
    camera = game.camera

    left = math.floor((camera.x - W / 2) / 512)
    right = math.floor((camera.x + W / 2) / 512)
    top = math.floor((camera.y - H / 2) / 512)
    bottom = math.floor((camera.y + H / 2) / 512)

    for x in range(left, right + 1):
        for y in range(top, bottom + 1):
            key = (
                name,
                bool(x % 2),
                bool(y % 2),
            )

            if key not in app.floor_cache:
                image = app.replacements.get(name)

                if image is None:
                    tile = pg.Surface((512, 512))
                    tile.fill((30, 38, 55))

                else:
                    tile = pg.transform.scale(
                        image,
                        (512, 512),
                    )

                # 번갈아 뒤집어 청크 경계 연결
                app.floor_cache[key] = pg.transform.flip(
                    tile,
                    key[1],
                    key[2],
                )

            canvas.blit(
                app.floor_cache[key],
                app.screen(Vec(x * 512, y * 512)),
            )