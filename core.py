from __future__ import annotations

from dataclasses import dataclass, field
import math
import random


# 화면 크기
W, H = 1280, 720

# 공격과 처치 경험치 기본값
BASE_DAMAGE = 25
MONSTER_XP = 25

# 강화 스킬
SKILLS = {
    "power": ("공격력", "모든 공격 피해 배율 +12%"),
    "haste": ("공격 속도", "발사 간격 -0.04초"),
    "multi": ("추가 발사", "40도 부채꼴 야구공 +1"),
    "pierce": ("관통", "추가 관통 +1"),
    "blast": ("폭발", "직접 처치 시 범위 폭발"),
    "chain": ("연쇄", "180px 이내 추가 타격 +1"),
    "size": ("야구공 크기", "반경 +2px"),
    "speed": ("이동 속도", "이동 속도 +20px/s"),
    "health": ("최대 HP", "최대/현재 HP +20"),
    "regen": ("재생", "5초마다 회복량 +3 HP"),
    "armor": ("피해 감소", "모든 피해 감소 +5%"),
    "shield": ("방어막", "1회 피해 차단 / 재생성 주기 단축"),
    "debt_count": ("회귀 수 감소", "각 회귀 탄환 제거 확률 +10%"),
    "debt_speed": ("회귀 속도 감소", "회귀 속도 -20px/s"),
    "debt_wait": ("회귀 쿨타임", "회귀 종료 후 대기 +0.5초"),
    "absorb": ("회귀 흡수", "60px 내 흡수 확률 +15%"),
    "debt_damage": ("회귀 탄환 피해", "적 접촉 시 피해 확률 +20%"),
    "orbit": ("회전 공격", "회전 공격체 +1 / 범위·속도 증가"),
}


# 이동과 방향 계산
@dataclass
class Vec:
    x: float = 0
    y: float = 0

    def __add__(self, other):
        return Vec(self.x + other.x, self.y + other.y)

    def __sub__(self, other):
        return Vec(self.x - other.x, self.y - other.y)

    def __mul__(self, value):
        return Vec(self.x * value, self.y * value)

    def length(self):
        return math.hypot(self.x, self.y)

    def unit(self):
        if self.length():
            return self * (1 / self.length())
        return Vec(1, 0)

    def copy(self):
        return Vec(self.x, self.y)


# 각도를 방향으로 변환
def direction(angle):
    return Vec(math.cos(angle), math.sin(angle))


# 빠르게 이동하는 탄환의 충돌 거리
def segment_distance(position, start, end):
    delta = end - start
    length_squared = delta.length() ** 2 or 1

    projection = (
        (position.x - start.x) * delta.x
        + (position.y - start.y) * delta.y
    ) / length_squared

    ratio = max(0, min(1, projection))
    nearest = start + delta * ratio

    return (position - nearest).length()


# 몬스터와 보스 정보
@dataclass
class Enemy:
    id: int
    p: Vec
    hp: float
    boss: bool = False
    orbit_hit: float = -100
    hit_until: float = 0

    @property
    def radius(self):
        return 32 if self.boss else 14


# 일반·회귀·보스 탄환 정보
@dataclass
class Ball:
    p: Vec
    v: Vec
    kind: str = "normal"
    age: float = 0
    distance: float = 0
    radius: float = 5
    damage: float = BASE_DAMAGE
    hits: set = field(default_factory=set)
    group: int = 0
    absorb_checked: bool = False
    pierce: float = 0


# 경험치 구슬 정보
@dataclass
class Orb:
    p: Vec
    xp: int = MONSTER_XP
    tracking: bool = False

    @property
    def radius(self):
        if self.xp < 20:
            return 6
        if self.xp < 50:
            return 8
        if self.xp < 100:
            return 10
        return 12


# 구급상자 정보
@dataclass
class Medkit:
    p: Vec
    born: float
    chunk: tuple | None = None
    available: bool = True
    respawn: float = 0


# 전투와 스테이지 진행
class Game:
    # 새 게임 초기화
    def __init__(self, seed=None):
        self.audio_events = []
        self.rng = random.Random(seed)

        # 플레이어와 성장
        self.p = Vec()
        self.hp = 100
        self.bonus_hp = 0
        
        self.skills = dict.fromkeys(SKILLS, 0)
        self.skills["chain"] = 1
        self.skills["blast"] = 1

        self.level = 1
        self.xp = 0
        self.pending = 0
        self.choices = []

        # 스테이지와 기록
        self.stage = 1
        self.stage_time = 0.0
        self.time = 0.0
        self.kills = 0
        self.kill_score = 0
        self.stage_start_kills = 0
        self.stage_start_score = 0

        # 필드 객체
        self.enemies = []
        self.balls = []
        self.orbs = []
        self.medkits = []
        self.chunks = set()

        # 공격·피격 효과
        self.effects = []
        self.hit_effects = []
        self.player_hit_until = 0

        # 발사와 몬스터 생성
        self.uid = 0
        self.group = 0
        self.chain_owners = {}
        self.shot_cd = 0.0
        self.spawn_cd = 0.0

        # 피격·넉백·무적
        self.invuln = 0.0
        self.knock = Vec()
        self.knock_time = 0.0

        # 재생과 방어막
        self.regen_time = 0.0
        self.shield_time = 0.0
        self.shield = False

        # 회전 공격
        self.orbit_age = 0.0
        self.orbit_rest = 0.0
        self.orbit_active = True

        # 회귀 탄환
        self.debt_phase = "count"
        self.debt_timer = 0.0
        self.shots = 0
        self.last_debt_count = 0

        # 진행 상태
        self.state = "playing"
        self.after_choices = None
        self.warning = 0.0
        self.victory = 0.0

        # 보스 공격
        self.boss_mode = "chase"
        self.boss_timer = 2.0
        self.boss_shot = 4.0
        self.dash_cd = 2.0
        self.dash_dir = Vec()
        self.dash_hit = False
        self.fan = True
        self.ring_offset = False

    # 최대 체력
    @property
    def max_hp(self):
        return 100 + 20 * self.skills["health"] + self.bonus_hp

    # 다음 레벨 필요 경험치
    @property
    def need(self):
        return 30 + 20 * (self.level - 1)

    # 일반·폭발·연쇄·회귀 피해 스킬의 공격력
    @property
    def power(self):
        return BASE_DAMAGE + 3 * self.skills["power"]

    # 회전 공격 피해
    @property
    def orbit_damage(self):
        level = self.skills["orbit"]

        if level == 0:
            return 0

        base = BASE_DAMAGE + 2 * (level - 1)
        return math.ceil(base * self.power / BASE_DAMAGE)

    # 처치 점수와 생존 점수
    @property
    def score(self):
        return self.kill_score + int(self.time)

    # 전투 정지 여부
    @property
    def paused(self):
        return self.state != "playing" or bool(self.choices)

    # 피격 효과 등록
    def show_hit(self, position, damage, player=False):
        self.hit_effects.append(
            (position.copy(), damage, player, self.time)
        )
        self.hit_effects = self.hit_effects[-150:]

    # 경험치 지급과 레벨업
    def add_xp(self, amount):
        self.xp += amount

        while self.xp >= self.need:
            self.xp -= self.need
            self.level += 1
            self.audio_events.append("levelup")

            if all(value == 5 for value in self.skills.values()):
                self.bonus_hp += 10
                self.hp += 10
            else:
                self.pending += 1

        self.offer()

    # 강화 후보 추첨
    def offer(self):
        if self.choices:
            return

        
        attack_skills = {
            "power",
            "haste",
            "multi",
            "pierce",
            "blast",
            "chain",
            "size",
            "orbit",
            "debt_damage",
        }

        eligible = [
            key
            for key, level in self.skills.items()
            if level < 5
        ]

        while self.pending and not eligible:
            self.pending -= 1
            self.bonus_hp += 10
            self.hp += 10

        if self.pending:
            self.choices = self.rng.sample(
                eligible,
                min(3, len(eligible)),
            )

    # 선택한 강화 적용
    def choose(self, index):
        if not 0 <= index < len(self.choices):
            return

        key = self.choices[index]
        self.skills[key] += 1

        if key == "health":
            self.hp = min(self.max_hp, self.hp + 20)

        if key == "regen" and self.skills[key] == 1:
            self.regen_time = 0

        if key == "shield" and self.skills[key] == 1:
            self.shield_time = 0

        if key == "orbit" and self.skills[key] in (1, 5):
            self.orbit_active = True
            self.orbit_age = 0
            self.orbit_rest = 0

        self.pending -= 1
        self.choices = []
        self.offer()

        if not self.choices and self.after_choices:
            self.state = self.after_choices
            self.after_choices = None

    # 화면 바깥 생성 위치
    def edge(self):
        positions = [
            Vec(self.rng.uniform(-640, 640), -390),
            Vec(self.rng.uniform(-640, 640), 390),
            Vec(-670, self.rng.uniform(-360, 360)),
            Vec(670, self.rng.uniform(-360, 360)),
        ]
        return self.p + positions[self.rng.randrange(4)]

    # 몬스터와 보스 생성
    def spawn(self, boss=False):
        self.uid += 1

        duration = 40 if self.stage == 3 else 20
        portion = min(2, int(self.stage_time / duration))

        hp = (
            12000
            if boss
            else 25 + 20 * (self.stage - 1) + 10 * portion
        )

        self.enemies.append(
            Enemy(
                id=self.uid,
                p=self.edge(),
                hp=hp,
                boss=boss,
            )
        )

    # 야구공 발사
    def shoot(self, aim):
        count = 1 + self.skills["multi"]
        self.group += 1

        base_angle = math.atan2(aim.y, aim.x)
        combo = (
            self.skills["pierce"] == 5
            and self.skills["size"] > 0
        )

        for index in range(count):
            spread = (
                math.radians(-20 + 40 * index / (count - 1))
                if count > 1
                else 0
            )
            angle = base_angle + spread

            self.balls.append(
                Ball(
                    p=self.p.copy(),
                    v=direction(angle) * 600,
                    radius=5 + 2 * self.skills["size"] + 10 * combo,
                    damage=self.power,
                    group=self.group,
                    pierce=(
                        math.inf
                        if combo
                        else self.skills["pierce"]
                    ),
                )
            )

        if self.debt_phase == "count":
            self.shots += count

        self.shot_cd = 0.4 - 0.04 * self.skills["haste"]
        self.audio_events.append("attack")

    # 폭발 피해
    def explosion(self, position):
        level = self.skills["blast"]

        if not level:
            return

        radius = 30 + 10 * level
        self.audio_events.append("blast")

        self.effects.append(
            (
                "blast",
                position.copy(),
                position.copy(),
                radius,
                0.22,
            )
        )

        for enemy in self.enemies:
            distance = (enemy.p - position).length()

            if enemy.hp > 0 and distance <= radius + enemy.radius:
                self.hurt(enemy, self.power)

    # 적 피해·처치·보상
    def hurt(self, enemy, damage, direct=False):
        if enemy.hp <= 0 or self.state != "playing":
            return

        if damage <= 0:
            return

        enemy.hit_until = self.time + 0.14
        self.show_hit(enemy.p, damage)
        enemy.hp -= damage

        if enemy.hp > 0:
            return

        # 최종 보스 처치
        if enemy.boss:
            self.kill_score += 500
            self.state = "victory"
            self.victory = 4.0
            self.choices = []
            self.pending = 0
            return

        # 일반 몬스터 처치
        self.kills += 1
        self.kill_score += 10
        self.drop_xp(enemy.p)

        if self.rng.random() < 0.05:
            self.medkits.append(
                Medkit(enemy.p.copy(), self.time)
            )

        if direct:
            self.explosion(enemy.p)

    # 25 XP 구슬 생성과 통합
    def drop_xp(self, position):
        total = MONSTER_XP
        remaining = []

        for orb in self.orbs:
            can_merge = (
                not orb.tracking
                and (orb.p - position).length() <= 20
            )

            if can_merge:
                total += orb.xp
            else:
                remaining.append(orb)

        self.orbs = remaining
        self.orbs.append(Orb(position.copy(), total))

    # 연쇄 공격
    def chain(self, first):
        seen = {first.id}
        current = first

        for _ in range(self.skills["chain"]):
            candidates = [
                enemy
                for enemy in self.enemies
                if enemy.hp > 0
                and enemy.id not in seen
                and (enemy.p - current.p).length() <= 180
            ]

            if not candidates:
                # 보스 단독 연쇄 추가 타격
                if (
                    current is first
                    and first.boss
                    and first.hp > 0
                ):
                    self.hurt(first, self.power)
                    self.audio_events.append("chain")

                    if self.skills["blast"] == 5:
                        self.explosion(first.p)

                break

            target = min(
                candidates,
                key=lambda enemy: (enemy.p - current.p).length(),
            )
            seen.add(target.id)

            self.effects.append(
                (
                    "chain",
                    current.p.copy(),
                    target.p.copy(),
                    0,
                    0.16,
                )
            )
            self.audio_events.append("chain")

            self.hurt(target, self.power)

            if self.skills["blast"] == 5:
                self.explosion(target.p)

            current = target

    # 스테이지 전환 시 필드 초기화
    def reset_field(self):
        self.balls.clear()
        self.enemies.clear()
        self.medkits.clear()
        self.chunks.clear()
        self.effects.clear()
        self.hit_effects.clear()
        self.chain_owners.clear()

        self.player_hit_until = 0

        self.shots = 0
        self.debt_timer = 0
        self.debt_phase = "count"

        self.regen_time = 0
        self.shield_time = 0

        self.orbit_age = 0
        self.orbit_rest = 0
        self.orbit_active = True

        self.shot_cd = 0
        self.spawn_cd = 0
        self.invuln = 0
        self.knock_time = 0

    # 남은 경험치 수집과 스테이지 종료
    def transition(self):
        remaining_xp = sum(orb.xp for orb in self.orbs)

        self.orbs.clear()
        self.reset_field()
        self.add_xp(remaining_xp)

        target = (
            "stage_clear"
            if self.stage < 3
            else "boss_warning"
        )
        self.warning = 2.0

        if self.choices:
            self.after_choices = target
        else:
            self.state = target

    # 다음 스테이지 시작
    def next_stage(self):
        self.stage += 1
        self.stage_time = 0
        self.hp = self.max_hp
        self.state = "playing"

        self.stage_start_kills = self.kills
        self.stage_start_score = self.score

    # 회전 공격체 위치
    def orbit_positions(self):
        level = self.skills["orbit"]

        if not level or not self.orbit_active:
            return []

        return [
            self.p
            + direction(
                self.time * math.tau * (0.25 + 0.15 * level)
                + index * math.tau / level
            )
            * (35 + 15 * level)
            for index in range(level)
        ]

        # 회귀 집계·경고·생성·다음 집계 대기
    def update_debt(self, dt):
        self.debt_timer += dt

        # 3초 동안 발사량 집계
        if self.debt_phase == "count":
            if self.debt_timer >= 3:
                self.debt_phase = "warning"
                self.audio_events.append("warning")
                self.debt_timer = 0

        # 1초 경고 후 회귀 탄환 생성
        elif self.debt_phase == "warning":
            if self.debt_timer >= 1:
                self.last_debt_count = min(
                    25,
                    math.ceil(self.shots * 0.5),
                )
                self.shots = 0

                for _ in range(self.last_debt_count):
                    # 회귀 수 감소 스킬
                    remove_chance = (
                        0.1 * self.skills["debt_count"]
                    )

                    if self.rng.random() < remove_chance:
                        continue

                    # 생성 순간 플레이어를 향해 조준
                    position = self.edge()
                    speed = (
                        220
                        - 20 * self.skills["debt_speed"]
                    )

                    self.balls.append(
                        Ball(
                            p=position,
                            v=(self.p - position).unit() * speed,
                            kind="debt",
                            radius=7,
                        )
                    )

                # 회귀 시작 시점부터 4초 측정
                self.debt_phase = "active"
                self.debt_timer = 0

        # 탄환 소멸 여부와 관계없이 4초 후 새 집계
        elif self.debt_phase == "active":
            if self.debt_timer >= 4:
                self.debt_phase = "count"
                self.debt_timer = 0
                self.shots = 0

    # 보스 이동과 공격
    def update_boss(self, enemy, dt):
        self.dash_cd -= dt
        self.boss_shot -= dt
        self.boss_timer -= dt

        # 돌진 예고
        if self.boss_mode == "aim":
            if self.boss_timer <= 0:
                self.dash_dir = (self.p - enemy.p).unit()
                self.boss_mode = "dash"
                self.boss_timer = 0.6
                self.dash_hit = False

        # 돌진 이동
        elif self.boss_mode == "dash":
            enemy.p = enemy.p + self.dash_dir * 500 * dt

            if self.boss_timer <= 0:
                self.boss_mode = "chase"
                self.dash_cd = 6

        # 다음 돌진 준비
        elif self.dash_cd <= 0:
            self.boss_mode = "aim"
            self.boss_timer = 0.8

        # 부채꼴·방사형 탄막
        elif self.boss_shot <= 0:
            aim_angle = math.atan2(
                self.p.y - enemy.p.y,
                self.p.x - enemy.p.x,
            )

            if self.fan:
                angles = [
                    aim_angle + math.radians(-30 + 15 * index)
                    for index in range(5)
                ]
            else:
                angles = [
                    index * math.tau / 8
                    + math.radians(22.5) * self.ring_offset
                    for index in range(8)
                ]

            for angle in angles:
                self.balls.append(
                    Ball(
                        p=enemy.p.copy(),
                        v=direction(angle) * 220,
                        kind="boss",
                        radius=7,
                        damage=15,
                    )
                )

            if not self.fan:
                self.ring_offset = not self.ring_offset

            self.fan = not self.fan
            self.boss_shot = 4

        # 일반 추적
        else:
            enemy.p = (
                enemy.p
                + (self.p - enemy.p).unit() * 170 * dt
            )

    # 새 청크와 구급상자 생성
    def update_chunks(self):
        center_x = math.floor(self.p.x / 512)
        center_y = math.floor(self.p.y / 512)

        for x in range(center_x - 2, center_x + 3):
            for y in range(center_y - 2, center_y + 3):
                key = (x, y)

                if key in self.chunks:
                    continue

                self.chunks.add(key)

                if self.rng.random() < 0.1:
                    position = Vec(
                        x * 512 + self.rng.uniform(24, 488),
                        y * 512 + self.rng.uniform(24, 488),
                    )

                    if (position - self.p).length() < 80:
                        position = (
                            position
                            + (position - self.p).unit() * 80
                        )

                    self.medkits.append(
                        Medkit(position, self.time, key)
                    )

    # 한 프레임의 전투 진행
    def tick(self, dt, move=Vec(), aim=Vec(1, 0), fire=False):
        if self.choices:
            return

        # 보스 등장 경고
        if self.state == "boss_warning":
            self.warning -= dt

            if self.warning <= 0:
                self.spawn(True)
                self.state = "playing"

            return

        # 승리 연출
        if self.state == "victory":
            self.victory -= dt

            if self.victory <= 0:
                self.state = "clear"

            return

        if self.state != "playing":
            return

        # 전투 시간과 효과 수명
        self.time += dt
        self.stage_time += dt
        self.invuln = max(0, self.invuln - dt)

        self.hit_effects = [
            effect
            for effect in self.hit_effects
            if self.time - effect[3] < 0.6
        ]

        # 스테이지 종료 판정
        duration = 120 if self.stage == 3 else 60
        has_boss = any(enemy.boss for enemy in self.enemies)

        if not has_boss and self.stage_time >= duration:
            self.transition()
            return

        # 플레이어 이동
        move_scale = min(1, 1 / (move.length() or 1))
        move_speed = 250 + 20 * self.skills["speed"]

        self.p = self.p + move * (move_scale * move_speed * dt)

        # 피격 넉백
        if self.knock_time > 0:
            self.p = (
                self.p
                + self.knock * min(dt, self.knock_time)
            )
            self.knock_time -= dt

        # 일반 발사와 회귀 주기
        self.shot_cd -= dt

        if fire and self.shot_cd <= 0:
            self.shoot(aim)

        self.update_debt(dt)

        boss = next(
            (
                enemy
                for enemy in self.enemies
                if enemy.boss and enemy.hp > 0
            ),
            None,
        )

        # 일반 몬스터 생성과 러시
        if not boss:
            self.update_chunks()
            self.spawn_cd += dt

            rush = 0

            if self.stage == 3:
                if 50 <= self.stage_time < 60:
                    rush = 16
                elif 100 <= self.stage_time < 120:
                    rush = 30

            if rush:
                missing = max(0, rush - len(self.enemies))

                for _ in range(missing):
                    self.spawn()

            elif self.spawn_cd >= 1:
                self.spawn_cd %= 1

                portion_duration = 40 if self.stage == 3 else 20
                portion = min(
                    2,
                    int(self.stage_time / portion_duration),
                )

                spawn_table = (
                    [2, 3, 4],
                    [4, 5, 6],
                    [6, 8, 10],
                )
                count = spawn_table[self.stage - 1][portion]

                for _ in range(
                    min(count, 100 - len(self.enemies))
                ):
                    self.spawn()

        else:
            self.update_boss(boss, dt)

        # 일반 몬스터 추적
        for enemy in self.enemies:
            if not enemy.boss and enemy.hp > 0:
                enemy.p = (
                    enemy.p
                    + (self.p - enemy.p).unit() * 130 * dt
                )

        # 가까운 몬스터끼리 분리
        bins = {}

        for enemy in self.enemies:
            key = (
                math.floor(enemy.p.x / 32),
                math.floor(enemy.p.y / 32),
            )
            bins.setdefault(key, []).append(enemy)

        for enemy in self.enemies:
            if enemy.boss:
                continue

            x = math.floor(enemy.p.x / 32)
            y = math.floor(enemy.p.y / 32)

            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for other in bins.get((x + dx, y + dy), []):
                        delta = enemy.p - other.p
                        distance = delta.length()

                        if other is not enemy and distance < 28:
                            enemy.p = (
                                enemy.p
                                + delta.unit()
                                * (28 - distance)
                                * dt
                                * 2
                            )

        # 탄환 이동과 충돌
        live_balls = []
        damage_events = []

        for ball in self.balls:
            old_position = ball.p.copy()

            ball.p = ball.p + ball.v * dt
            ball.age += dt
            ball.distance += ball.v.length() * dt

            expired = (
                (ball.kind == "normal" and ball.distance > 850)
                or (ball.kind == "debt" and ball.age >= 10)
                or (ball.kind == "boss" and ball.distance >= 700)
            )

            if expired:
                continue

            # 일반 야구공 타격
            if ball.kind == "normal":
                collisions = sorted(
                    [
                        enemy
                        for enemy in self.enemies
                        if enemy.hp > 0
                        and enemy.id not in ball.hits
                        and segment_distance(
                            enemy.p,
                            old_position,
                            ball.p,
                        ) <= enemy.radius + ball.radius
                    ],
                    key=lambda enemy: (
                        enemy.p - old_position
                    ).length(),
                )

                for enemy in collisions:
                    if enemy.hp <= 0:
                        continue

                    ball.hits.add(enemy.id)
                    self.hurt(enemy, ball.damage, direct=True)

                    owner = self.chain_owners.setdefault(
                        ball.group,
                        id(ball),
                    )

                    if owner == id(ball):
                        self.chain(enemy)

                    if len(ball.hits) > ball.pierce:
                        break

                if len(ball.hits) > ball.pierce:
                    continue

            else:
                # 회귀 흡수
                if ball.kind == "debt":
                    absorb_combo = (
                        self.skills["absorb"] == 5
                        and self.skills["regen"] > 0
                    )
                    absorb_radius = 120 if absorb_combo else 60

                    can_try_absorb = (
                        self.skills["absorb"] > 0
                        and not ball.absorb_checked
                        and segment_distance(
                            self.p,
                            old_position,
                            ball.p,
                        ) <= absorb_radius
                    )

                    if can_try_absorb:
                        ball.absorb_checked = True

                        success = (
                            absorb_combo
                            or self.rng.random()
                            < 0.15 * self.skills["absorb"]
                        )

                        if success:
                            self.add_xp(
                                math.ceil(self.need * 0.05)
                            )
                            continue

                    # 회귀 탄환의 적 피해 스킬
                    for enemy in self.enemies:
                        contact = (
                            enemy.hp > 0
                            and enemy.id not in ball.hits
                            and segment_distance(
                                enemy.p,
                                old_position,
                                ball.p,
                            ) <= enemy.radius + 7
                        )

                        if not contact:
                            continue

                        ball.hits.add(enemy.id)

                        if (
                            self.rng.random()
                            < 0.2 * self.skills["debt_damage"]
                        ):
                            self.hurt(enemy, self.power)

                # 적 탄환의 플레이어 접촉
                if segment_distance(
                    self.p,
                    old_position,
                    ball.p,
                ) <= 19:
                    amount = 10 if ball.kind == "debt" else 15

                    damage_events.append(
                        (amount, old_position, "빚 탄환" if ball.kind == "debt" else "적 탄환")
                    )
                    continue

            live_balls.append(ball)

        self.balls = live_balls

        # 종료된 발사 묶음 정리
        active_groups = {
            ball.group
            for ball in live_balls
            if ball.kind == "normal"
        }
        self.chain_owners = {
            key: value
            for key, value in self.chain_owners.items()
            if key in active_groups
        }

        # 회전 공격 시간과 피해
        orbit_level = self.skills["orbit"]

        if orbit_level:
            if orbit_level == 5:
                self.orbit_active = True

            if self.orbit_active:
                self.orbit_age += dt

                if (
                    orbit_level < 5
                    and self.orbit_age >= 4 + orbit_level
                ):
                    self.orbit_active = False
                    self.orbit_rest = 18 - 3 * orbit_level

            else:
                self.orbit_rest -= dt

                if self.orbit_rest <= 0:
                    self.orbit_active = True
                    self.orbit_age = 0

            for enemy in self.enemies:
                contact = any(
                    (enemy.p - position).length()
                    <= enemy.radius + 5 + 3 * orbit_level
                    for position in self.orbit_positions()
                )

                if (
                    enemy.hp > 0
                    and self.time - enemy.orbit_hit >= 0.2
                    and contact
                ):
                    enemy.orbit_hit = self.time
                    self.hurt(enemy, self.orbit_damage)

        if self.state == "victory":
            return

        # 플레이어와 적의 물리 충돌
        for enemy in self.enemies:
            if enemy.hp <= 0:
                continue

            delta = self.p - enemy.p
            distance = delta.length()

            if distance <= 12 + enemy.radius + 0.1:
                dash = (enemy.boss and self.boss_mode == "dash")
                if not dash or not self.dash_hit:
                    amount = (25 if dash else 15 if enemy.boss else 10)
                    damage_events.append(
                    (amount, enemy.p.copy(), "보스 돌진" if dash else "보스 접촉" if enemy.boss else "몬스터 접촉"))

                    if dash:
                        self.dash_hit = True

                self.p = (enemy.p + delta.unit() * (12 + enemy.radius))

        # 플레이어 피해·방어막·넉백
        if damage_events and self.invuln <= 0:
            amount, origin, source = max(
                damage_events,
                key=lambda event: event[0],)
            self.invuln = 0.5

            if self.shield:
                self.shield = False
                self.shield_time = 0

            else:
                actual_damage = math.ceil(
                    amount * (1 - 0.05 * self.skills["armor"]))

                self.hp -= actual_damage
                self.player_hit_until = self.time + 0.16
                self.show_hit(
                    self.p,
                    actual_damage,
                    player=True,)

                self.knock = (
                    (self.p - origin).unit() * (40 / 0.15))
                self.knock_time = 0.15

                if self.hp <= 0:
                    self.hp = 0
                    self.death_cause = source
                    self.state = "over"
                    self.choices = []
                    self.pending = 0
                    return

        self.enemies = [
            enemy
            for enemy in self.enemies
            if enemy.hp > 0]

        # 경험치 구슬 추적과 획득
        remaining_orbs = []

        for orb in self.orbs:
            if (orb.p - self.p).length() <= 110:
                orb.tracking = True

            if orb.tracking:
                delta = self.p - orb.p

                orb.p = (
                    orb.p
                    + delta.unit()
                    * min(delta.length(), 400 * dt)
                )

            if (orb.p - self.p).length() <= 12 + orb.radius:
                self.add_xp(orb.xp)
            else:
                remaining_orbs.append(orb)

        self.orbs = remaining_orbs

        # 구급상자 획득과 재생성
        for medkit in self.medkits:
            if (
                not medkit.available
                and self.time >= medkit.respawn
            ):
                medkit.available = True

                if (medkit.p - self.p).length() < 24:
                    medkit.p = (
                        self.p
                        + (medkit.p - self.p).unit() * 25
                    )

            can_collect = (
                medkit.available
                and self.hp < self.max_hp
                and (medkit.p - self.p).length() <= 24
            )

            if can_collect:
                self.hp = min(self.max_hp, self.hp + 30)

                if medkit.chunk is not None:
                    medkit.available = False
                    medkit.respawn = self.time + 120
                else:
                    medkit.born = -10000

        self.medkits = [
            medkit
            for medkit in self.medkits
            if medkit.chunk is not None
            or self.time - medkit.born < 60
        ]

        # 재생 스킬
        if self.skills["regen"]:
            self.regen_time += dt

            if self.regen_time >= 5:
                self.regen_time %= 5
                self.hp = min(
                    self.max_hp,
                    self.hp + 3 * self.skills["regen"],
                )

        # 방어막 재생성
        if self.skills["shield"] and not self.shield:
            self.shield_time += dt
            interval = 28 - 3 * self.skills["shield"]

            if self.shield_time >= interval:
                self.shield = True
                self.shield_time = 0

        # 공격 효과 수명
        self.effects = [
            (kind, start, end, radius, remaining - dt)
            for kind, start, end, radius, remaining in self.effects
            if remaining > dt
        ]

    # 최종 기록
    def stats(self):
        return {
            "score": self.score,
            "survival": round(self.time, 2),
            "level": self.level,
            "kills": self.kills,
            "stage": self.stage,
        }
