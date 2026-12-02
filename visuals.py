"""배트 투사체와 방어막 생성 효과."""

import math
from pathlib import Path

import pygame as pg


class BattleVisuals:
    # 배트의 이미지와 효과
        # 야구공·배트 이미지와 효과 상태 준비
    def __init__(self, assets_dir):
        assets_dir = Path(assets_dir)

        # 야구공 이미지
        image = pg.image.load(
            assets_dir / "baseball.png"
        ).convert_alpha()

        self.baseball = image.subsurface(
            image.get_bounding_rect()
        ).copy()

        self.baseball_cache = {}

        # 배트 이미지
        image = pg.image.load(
            assets_dir / "bat_cut.png"
        ).convert_alpha()

        self.bat = image.subsurface(
            image.get_bounding_rect()
        ).copy()

        self.bat_cache = {}

        # 방어막 효과 상태
        self.game = None
        self.previous_shield = False
        self.shield_born = -100.0

    # 기본 공격을 야구공 이미지로 표시
    def draw_baseball(self, canvas, ball, position):
        # 기존 야구공 지름에 맞춰 표시
        diameter = max(2, round(ball.radius * 2))

        # 같은 크기의 이미지는 재사용
        if diameter not in self.baseball_cache:
            self.baseball_cache[diameter] = (
                pg.transform.smoothscale(
                    self.baseball,
                    (diameter, diameter),
                )
            )

        sprite = self.baseball_cache[diameter]

        canvas.blit(
            sprite,
            sprite.get_rect(center=position),
        )


    # 일반공격을 회전하는 배트로 
    def draw_bat(self, canvas, ball, position):
        # 배트 표시 크기: 기존 충돌 반경의 6배
        length = max(
            12,
            min(512, round(ball.radius * 6)),
        )

        # 진행 방향과 날아가는 시간에 따라 회전
        flight_angle = math.degrees(
            math.atan2(ball.v.y, ball.v.x)
        )

        angle = (
            -flight_angle
            - 55
            - ball.age * 720
        ) % 360

        angle = int(angle / 15) * 15
        key = (length, angle)

        # 같은 크기,각도의 이미지는 재사용
        if key not in self.bat_cache:
            ratio = length / max(self.bat.get_size())

            size = (
                max(
                    1,
                    round(self.bat.get_width() * ratio),
                ),
                max(
                    1,
                    round(self.bat.get_height() * ratio),
                ),
            )

            sprite = pg.transform.scale(
                self.bat,
                size,
            )
            sprite = pg.transform.rotate(
                sprite,
                angle,
            )

            self.bat_cache[key] = sprite

        sprite = self.bat_cache[key]

        canvas.blit(
            sprite,
            sprite.get_rect(center=position),
        )

    # 방어막 생성 효과와 유지 중인 방어막 표시
    def draw_shield(self, canvas, game, center):
        # 새 게임이면 효과 상태 초기화
        if self.game is not game:
            self.game = game
            self.previous_shield = False
            self.shield_born = -100.0

        # 방어막이 새로 생긴 순간 기록
        if game.shield and not self.previous_shield:
            self.shield_born = game.time

        self.previous_shield = game.shield

        if not game.shield:
            return

        age = max(
            0,
            game.time - self.shield_born,
        )

        # 생성 직후 작은 구체가 커지는 효과
        progress = min(1, age / 0.45)
        ease = 1 - (1 - progress) ** 3
        radius = round(12 + 31 * ease)

        pulse = (
            math.sin(game.time * 4) + 1
        ) / 2

        layer = pg.Surface(
            (180, 180),
            pg.SRCALPHA,
        )
        origin = (90, 90)

        # 반투명 방어막 내부
        pg.draw.circle(
            layer,
            (70, 165, 255, 24),
            origin,
            radius,
        )

        # 방어막 테두리
        pg.draw.circle(
            layer,
            (
                85,
                190,
                255,
                round(140 + pulse * 70),
            ),
            origin,
            radius,
            2,
        )
        pg.draw.circle(
            layer,
            (155, 235, 255, 65),
            origin,
            radius + 4,
            1,
        )

        # 테두리를 따라 움직이는 빛
        orbit_angle = game.time * 1.8

        light = (
            round(
                90 + math.cos(orbit_angle) * radius
            ),
            round(
                90 + math.sin(orbit_angle) * radius
            ),
        )

        pg.draw.circle(
            layer,
            (220, 250, 255, 230),
            light,
            3,
        )

        # 생성 순간 퍼지는 고리와 빛 조각
        if age < 0.7:
            birth = age / 0.7
            alpha = round(230 * (1 - birth))
            ring_radius = round(18 + 60 * birth)

            pg.draw.circle(
                layer,
                (135, 225, 255, alpha),
                origin,
                ring_radius,
                2,
            )

            for index in range(8):
                angle = (
                    index * math.tau / 8
                    + age * 2
                )
                distance = 16 + 48 * birth

                x = round(
                    90 + math.cos(angle) * distance
                )
                y = round(
                    90 + math.sin(angle) * distance
                )

                pg.draw.circle(
                    layer,
                    (205, 250, 255, alpha),
                    (x, y),
                    3,
                )

        canvas.blit(
            layer,
            layer.get_rect(center=center),
        )

# 스테이지별 일반 몬스터와 보스 스킨
class EnemySkins:
    def __init__(self, assets_dir):
        assets_dir = Path(assets_dir)

        # 가로로 배치된 몬스터 3종
        sheet = pg.image.load(
            assets_dir / "monsters.png"
        ).convert_alpha()

        self.monsters = []
        self.monster_flashes = []

        width, height = sheet.get_size()

        for index in range(3):
            left = width * index // 3
            right = width * (index + 1) // 3

            cell = sheet.subsurface(
                pg.Rect(
                    left,
                    0,
                    right - left,
                    height,
                )
            ).copy()

            sprite = self.prepare(cell, 44)

            # 3스테이지 몬스터를 밝은 회청색으로 변경
            if index == 2:
                sprite.fill(
                    (110, 125, 140, 0),
                    special_flags=pg.BLEND_RGBA_ADD,
                )

            self.monsters.append(sprite)
            self.monster_flashes.append(
                self.flash(sprite)
            )

        # 최종 보스
        image = pg.image.load(
            assets_dir / "boss_shadow.png"
        ).convert_alpha()

        self.boss = self.prepare(image, 112)
        self.boss_flash = self.flash(self.boss)

    # 투명 여백 제거와 표시 크기 조정
    def prepare(self, image, size):
        bounds = image.get_bounding_rect()

        if bounds.width == 0 or bounds.height == 0:
            raise ValueError(
                "몬스터 이미지가 비어 있습니다."
            )

        image = image.subsurface(bounds).copy()
        ratio = size / max(image.get_size())

        scaled_size = (
            max(
                1,
                round(image.get_width() * ratio),
            ),
            max(
                1,
                round(image.get_height() * ratio),
            ),
        )

        return pg.transform.scale(
            image,
            scaled_size,
        )

    # 피격 순간 표시할 밝은 이미지
    def flash(self, sprite):
        image = sprite.copy()

        image.fill(
            (100, 100, 100, 0),
            special_flags=pg.BLEND_RGBA_ADD,
        )

        return image

    # 스테이지와 피격 상태에 맞는 스킨 표시
    def draw(
        self,
        canvas,
        enemy,
        position,
        stage,
        time,
    ):
        hit = time < enemy.hit_until

        if enemy.boss:
            sprite = (
                self.boss_flash
                if hit
                else self.boss
            )

        else:
            index = max(0, min(2, stage - 1))

            sprite = (
                self.monster_flashes[index]
                if hit
                else self.monsters[index]
            )

        # 발밑 그림자
        x, y = position
        shadow_width = 56 if enemy.boss else 28

        pg.draw.ellipse(
            canvas,
            (12, 17, 29),
            (
                x - shadow_width // 2,
                y + sprite.get_height() // 2 - 7,
                shadow_width,
                10,
            ),
        )

        canvas.blit(
            sprite,
            sprite.get_rect(center=position),
        )