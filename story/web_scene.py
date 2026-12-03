import asyncio
import base64
import json
from pathlib import Path
import math
import os
import random
import sys
import pygame


# 초기화
pygame.display.init()
pygame.font.init()
WEB_AUDIO = sys.platform == "emscripten"
if not WEB_AUDIO:
    try:
        if not pygame.mixer.get_init():
            pygame.mixer.init(buffer=2048)
    except pygame.error:
        pass

WIDTH, HEIGHT = 1920, 1080
window = pygame.display.get_surface() or pygame.display.set_mode((1280, 720))
screen = pygame.Surface((WIDTH, HEIGHT))
pygame.display.set_caption("내면의 빛 - 오프닝 스토리")
clock = pygame.time.Clock()
FPS = 60

# 색상 정의
BLACK = (12, 12, 16)
WHITE = (245, 245, 245)
ACCENT_GOLD = (255, 215, 90)
WARN_RED = (255, 110, 110)
SURPRISE_RED = (255, 75, 75)

# 기본 디렉토리 및 스케일
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
BG_DIR = os.path.join(BASE_DIR, "background")
CHAR_DIR = os.path.join(BASE_DIR, "char_img")
CHAR_SCALE = 1.5
FIXED_CHAR_SIZE = (140, 220)
CHAR_TYPE_INTERVAL = 0.085


# 1920×1080 연출 화면을 창 크기에 맞춰 표시
def present_scene():
    draw_story_controls()
    width, height = window.get_size()
    scale = min(width / WIDTH, height / HEIGHT)
    size = (max(1, int(WIDTH * scale)), max(1, int(HEIGHT * scale)))
    window.fill(BLACK)
    window.blit(
        pygame.transform.smoothscale(screen, size),
        ((width - size[0]) // 2, (height - size[1]) // 2),
    )
    pygame.display.flip()


# 창 좌표를 연출 화면 좌표로 변환
def story_mouse_position(position=None):
    if position is None:
        position = pygame.mouse.get_pos()
    width, height = window.get_size()
    scale = min(width / WIDTH, height / HEIGHT)
    return (
        (position[0] - (width - WIDTH * scale) / 2) / scale,
        (position[1] - (height - HEIGHT * scale) / 2) / scale,
    )


# 연출 화면 좌표를 실제 마우스 좌표로 변환
def set_story_mouse_position(position):
    # 브라우저는 마우스 포인터 강제 이동을 지원하지 않습니다.
    pass


def get_korean_font(size):
    font_path = Path(BASE_DIR).parent / "assets/fonts/NanumGothic-Regular.ttf"
    return pygame.font.Font(str(font_path), size)


font_title = get_korean_font(48)
font_warn = get_korean_font(26)
font_ui = get_korean_font(28)
font_ui_bold = get_korean_font(23)
font_btn = get_korean_font(26)
font_bubble = get_korean_font(30)



class StorySkipped(Exception):
    pass


class StoryClosed(Exception):
    pass


music_fade_remaining = 0.0
music_fade_total = 1.0
music_fade_volume = 0.55
SKIP_RECT = pygame.Rect(WIDTH - 240, 24, 210, 52)


def fade_music(milliseconds):
    if WEB_AUDIO:
        audio_js("for (const [id,v] of window.__openingAudio.voices) {if(v.group==='music') window.__openingAudio.stop(id," + str(max(0.025, milliseconds/1000)) + ");}")
        return
    global music_fade_remaining, music_fade_total, music_fade_volume
    music_fade_total = max(0.001, milliseconds / 1000)
    music_fade_remaining = music_fade_total
    if pygame.mixer.get_init():
        music_fade_volume = pygame.mixer.music.get_volume()


def update_music_fade(dt):
    if WEB_AUDIO:
        return
    global music_fade_remaining
    if music_fade_remaining > 0 and pygame.mixer.get_init():
        music_fade_remaining = max(0, music_fade_remaining - dt)
        pygame.mixer.music.set_volume(music_fade_volume * music_fade_remaining / music_fade_total)
        if music_fade_remaining == 0:
            pygame.mixer.music.stop()


def story_events():
    events = pygame.event.get()
    for event in events:
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            raise StorySkipped()
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if SKIP_RECT.collidepoint(story_mouse_position(event.pos)):
                raise StorySkipped()
    return events


def draw_story_controls():
    pygame.draw.rect(screen, (20, 29, 42), SKIP_RECT, border_radius=12)
    text = font_ui.render("건너뛰기 · ESC", True, WHITE)
    screen.blit(text, text.get_rect(center=SKIP_RECT.center))
    hint = font_ui_bold.render("ENTER 대사 진행 / 선택지는 마우스 클릭", True, (220, 225, 235))
    screen.blit(hint, (30, HEIGHT - 40))


# 웹에서는 SDL 믹서 대신 브라우저 오디오가 재생을 맡습니다.
def audio_js(source):
    from platform import window as browser_window
    return browser_window.eval("eval(" + json.dumps(source, ensure_ascii=True) + ")")


AUDIO_ENGINE_JS = r"""
(() => {
    if (window.__openingAudio) return;
    const ctx = new (window.AudioContext || window.webkitAudioContext)({latencyHint:'playback'});
    const master = ctx.createGain(); master.gain.value = 0.65;
    const limiter = ctx.createDynamicsCompressor();
    limiter.threshold.value = -12; limiter.knee.value = 18;
    limiter.ratio.value = 12; limiter.attack.value = 0.005; limiter.release.value = 0.15;
    master.connect(limiter); limiter.connect(ctx.destination);
    const a = {ctx, master, buffers:{}, voices:new Map(), next:0, pending:0, errors:[]};
    a.load = (key, encoded) => {
        a.pending++;
        const raw = atob(encoded);
        const bytes = Uint8Array.from(raw, c => c.charCodeAt(0));
        ctx.decodeAudioData(bytes.buffer).then(buffer => {a.buffers[key]=buffer;})
            .catch(() => {a.errors.push(key);})
            .finally(() => {a.pending--;});
    };
    a.stop = (id, seconds=0.025) => {
        const v = a.voices.get(id); if (!v) return;
        const now = ctx.currentTime;
        if (v.gain.gain.cancelAndHoldAtTime) v.gain.gain.cancelAndHoldAtTime(now);
        else {v.gain.gain.cancelScheduledValues(now); v.gain.gain.setValueAtTime(v.gain.gain.value,now);}
        v.gain.gain.linearRampToValueAtTime(0,now+seconds);
        try {v.source.stop(now+seconds+0.005);} catch (_) {}
        // Mark stopped immediately so scene state does not wait for the fade.
        a.voices.delete(id);
    };
    a.stopKey = key => {for (const [id,v] of a.voices) if(v.key===key) a.stop(id);};
    a.stopGroup = group => {for (const [id,v] of a.voices) if(v.group===group) a.stop(id);};
    a.play = (id,key,loop,volume,group) => {
        if (!a.buffers[key]) return;
        if (group==='music') a.stopGroup('music');
        if (ctx.state==='suspended') ctx.resume().catch(()=>{});
        const source=ctx.createBufferSource(), gain=ctx.createGain();
        source.buffer=a.buffers[key]; source.loop=loop;
        const now=ctx.currentTime;
        gain.gain.setValueAtTime(0,now);
        gain.gain.linearRampToValueAtTime(volume,now+0.015);
        source.connect(gain); gain.connect(master);
        const voice={source,gain,key,group};a.voices.set(id,voice);
        source.onended=()=>{if(a.voices.get(id)===voice)a.voices.delete(id);source.disconnect();gain.disconnect();};
        source.start();
    };
    const unlock = () => {if(ctx.state==='suspended')ctx.resume().catch(()=>{});};
    a.unlock=unlock;
    document.addEventListener('pointerdown',unlock,true);
    document.addEventListener('keydown',unlock,true);
    a.finish=()=>{
        a.stopGroup('sfx');a.stopGroup('music');
        document.removeEventListener('pointerdown',unlock,true);
        document.removeEventListener('keydown',unlock,true);
        setTimeout(()=>{ctx.close().catch(()=>{});a.buffers={};if(window.__openingAudio===a)delete window.__openingAudio;},100);
    };
    window.__openingAudio=a;
})();
"""


class BrowserChannel:
    def __init__(self, channel_id):
        self.channel_id = channel_id

    def get_busy(self):
        return bool(audio_js(f"window.__openingAudio.voices.has({self.channel_id})"))

    def stop(self):
        audio_js(f"window.__openingAudio.stop({self.channel_id});")

    def fadeout(self, milliseconds):
        audio_js(f"window.__openingAudio.stop({self.channel_id}, {max(0.025, milliseconds/1000)});")


class BrowserSound:
    def __init__(self, path, volume=0.8):
        self.key = Path(path).name
        self.volume = volume
        encoded = base64.b64encode(Path(path).read_bytes()).decode('ascii')
        audio_js(f"window.__openingAudio.load({json.dumps(self.key)}, {json.dumps(encoded)});")

    def set_volume(self, volume):
        self.volume = max(0.0, min(1.0, volume))

    def play(self, loops=0, group='sfx'):
        channel_id = int(audio_js("++window.__openingAudio.next"))
        audio_js(f"window.__openingAudio.play({channel_id}, {json.dumps(self.key)}, {json.dumps(loops < 0)}, {self.volume}, {json.dumps(group)});")
        return BrowserChannel(channel_id)

    def stop(self):
        audio_js(f"window.__openingAudio.stopKey({json.dumps(self.key)});")


def stop_effects():
    if WEB_AUDIO:
        audio_js("window.__openingAudio.stopGroup('sfx');")
    elif pygame.mixer.get_init():
        pygame.mixer.stop()


def stop_music():
    if WEB_AUDIO:
        audio_js("window.__openingAudio.stopGroup('music');")
    elif pygame.mixer.get_init():
        pygame.mixer.music.stop()


if WEB_AUDIO:
    audio_js(AUDIO_ENGINE_JS)


# 에셋

def find_audio_path(filename):
    for folder in ("sound", "sounds", "audio", ""):
        candidate = os.path.join(BASE_DIR, folder, filename)
        if os.path.exists(candidate):
            return candidate
    return os.path.join(BASE_DIR, filename)


def load_sfx(filename, volume=0.8):
    path = find_audio_path(filename)
    try:
        if WEB_AUDIO:
            return BrowserSound(path, volume * 0.7)
        snd = pygame.mixer.Sound(path)
        snd.set_volume(volume)
        return snd
    except Exception as e:
        print(f"[효과음 로드 오류] ({path}): {e}")
        return None


def load_bg_image(filename):
    path = os.path.join(BG_DIR, filename)
    try:
        img = pygame.image.load(path).convert()
        return pygame.transform.scale(img, (WIDTH, HEIGHT))
    except Exception as e:
        print(f"[배경 이미지 로드 오류] ({path}): {e}")
        return None


def load_scaled_image(filename, scale=CHAR_SCALE, width_offset=0, height_offset=0):
    """원본 비율 기반 스케일링 로더 (1컷 교실 장면 및 소품용)"""
    path = os.path.join(CHAR_DIR, filename)
    try:
        img = pygame.image.load(path).convert_alpha()
        new_w = max(1, int(img.get_width() * scale) + width_offset)
        new_h = max(1, int(img.get_height() * scale) + height_offset)
        return pygame.transform.scale(img, (new_w, new_h))
    except Exception as e:
        print(f"[이미지 로드 오류] ({path}): {e}")
        return None


def load_fixed_image(filename, width_offset=0, height_offset=0):
    """고정 해상도(140x220) 기반 스케일링 로더 (2컷 복도 및 3컷 옥상 장면용)"""
    path = os.path.join(CHAR_DIR, filename)
    try:
        img = pygame.image.load(path).convert_alpha()
        new_w = max(1, FIXED_CHAR_SIZE[0] + width_offset)
        new_h = max(1, FIXED_CHAR_SIZE[1] + height_offset)
        return pygame.transform.scale(img, (new_w, new_h))
    except Exception as e:
        print(f"[이미지 로드 오류] ({path}): {e}")
        return None


# 사운드 에셋 
RAIN_BGM_PATH = find_audio_path("in_rain.ogg")
RAIN_SOUND = BrowserSound(RAIN_BGM_PATH, 0.35) if WEB_AUDIO else None
SFX = {
    "thunder": load_sfx("Thunder.ogg", volume=0.85),
    "dlg_1": load_sfx("dialogue_sound_effects_1.ogg", volume=0.75),
    "dlg_2": load_sfx("dialogue_sound_effects_2.ogg", volume=0.75),
    "dlg_3": load_sfx("dialogue_sound_effects_3.ogg", volume=0.75),
    "walk": load_sfx("walk.ogg", volume=0.75),
    "att": load_sfx("att.ogg", volume=0.85),
    "run": load_sfx("run.ogg", volume=0.8),
    "surprise": load_sfx("surprise.ogg", volume=0.85),
}


def start_rain_bgm(volume=0.55):
    global music_fade_remaining
    music_fade_remaining = 0.0
    if WEB_AUDIO:
        RAIN_SOUND.set_volume(volume * 0.7)
        RAIN_SOUND.play(loops=-1, group="music")
        return
    try:
        pygame.mixer.music.load(RAIN_BGM_PATH)
        pygame.mixer.music.set_volume(volume)
        pygame.mixer.music.play(-1)
    except Exception as e:
        print(f"[빗소리 배경음 로드 오류] ({RAIN_BGM_PATH}): {e}")


# 배경 에셋 
BG_IMAGES = {
    "panel_1": load_bg_image("panel_p.png"),
    "panel_2": load_bg_image("panel_2.png"),
    "panel_3": load_bg_image("panel_3.png"),
}

# 1컷(교실) 캐릭터 에셋
P1_SPRITES = {
    "st1": load_scaled_image("st1.png"),
    "st2": load_scaled_image("st2.png"),
    "st2_w1": load_scaled_image("st2_w1.png"),
    "st2_w2": load_scaled_image("st2_w2.png"),
    "st2_att1": load_scaled_image("st2_att1.png"),
    "st2_att2": load_scaled_image("st2_att2.png"),
    "st3": load_scaled_image("st3.png"),
    "st3_d_1": load_scaled_image("st3_d_1.png", width_offset=-60, height_offset=-175),
    "st3_d_2": load_scaled_image("st3_d_2.png", width_offset=-60, height_offset=-175),
}
for i in range(1, 10):
    P1_SPRITES[f"st3_hit{i}"] = load_scaled_image(f"st3_hit{i}.png")

# 2컷(복도) 및 3컷(옥상) 캐릭터 에셋
P23_SPRITES = {
    "st3_d_1": load_fixed_image("st3_d_1.png"),
    "st3_d_2": load_fixed_image("st3_d_2.png"),
    "st3_run_1": load_fixed_image("st3_run_1.png"),
    "st3_run_2": load_fixed_image("st3_run_2.png"),
    "st3_run_3": load_fixed_image("st3_run_3.png"),
    "st3_run_4": load_fixed_image("st3_run_4.png"),
    "st3_fall_down": load_fixed_image("st3_fall_down.png", width_offset=-50, height_offset=-50),
    "hero_cut_stop": load_fixed_image("hero_cut_stop.png"),
    "hero_cut_surprise_stop": load_fixed_image("hero_cut_surprise_stop.png"),
    "hero_cut_surprise_stop2": load_fixed_image("hero_cut_surprise_stop2.png"),
    "hero_cut_surprise_up1": load_fixed_image("hero_cut_surprise_up1.png"),
    "hero_cut_surprise_up2": load_fixed_image("hero_cut_surprise_up2.png"),
    "hero_cut_surprise_walk": load_fixed_image("hero_cut_surprise_walk.png"),
    "hero_cut_surprise_walk1": load_fixed_image("hero_cut_surprise_walk1.png"),
    "hero_cut_surprise_walk2": load_fixed_image("hero_cut_surprise_walk2.png"),
    "hero_cut_att1": load_fixed_image("hero_cut_att1.png"),
    "hero_cut_att2": load_fixed_image("hero_cut_att2.png"),
}
BAT_CUT_IMG = load_scaled_image("bat_cut.png", scale=1.5)



# 헬퍼 클래스 / 함수
class DialogueManager:
    """대사 한 글자씩 타이핑 효과 및 대사 효과음 재생을 통합 관리합니다."""

    def __init__(self):
        self.timer = 0.0
        self.active_sfx = None
        self.finished = False

    def start(self, sfx_key=None):
        self.timer = 0.0
        self.finished = False
        if self.active_sfx is not None:
            self.active_sfx.stop()
        self.active_sfx = SFX.get(sfx_key) if sfx_key else None
        if self.active_sfx is not None:
            self.active_sfx.play(loops=-1)

    def stop_sfx(self):
        if not self.finished:
            self.finished = True
            if self.active_sfx is not None:
                self.active_sfx.stop()

    def skip_or_ready(self):
        """타이핑 중이면 즉시 완성하고 False 반환, 이미 완성 상태면 True 반환"""
        if not self.finished:
            self.timer = 999.0
            self.stop_sfx()
            return False
        return True

    def update(self, dt):
        self.timer += dt

    def get_visible_text(self, full_text, interval=CHAR_TYPE_INTERVAL):
        char_count = int(self.timer / interval) + 1
        if char_count >= len(full_text):
            self.stop_sfx()
            return full_text
        return full_text[:char_count]

    @property
    def bubble_progress(self):
        return min(1.0, self.timer / 0.35)


# 표시용 이미지 캐시
CHARACTER_RENDER_CACHE = {}


def draw_character(surface, sprite_dict, sprite_key, x, y,
                   offset_x=0, offset_y=0, red_tint_alpha=0):
    px = int(x + offset_x)
    py = int(y + offset_y)
    image = sprite_dict.get(sprite_key)
    if image is None:
        return py

    # 투명 픽셀의 RGB가 화면에 섞이지 않도록
    key = id(image)
    if key not in CHARACTER_RENDER_CACHE:
        CHARACTER_RENDER_CACHE[key] = image.premul_alpha()
    rendered = CHARACTER_RENDER_CACHE[key]
    rect = rendered.get_rect(center=(px, py))
    surface.blit(rendered, rect, special_flags=pygame.BLEND_PREMULTIPLIED)

    # 피격 색상에도 동일한 투명도 처리 
    if red_tint_alpha > 0:
        tint = image.copy()
        tint.fill(
            (255, 45, 45, int(min(255, red_tint_alpha))),
            special_flags=pygame.BLEND_RGBA_MULT,
        )
        surface.blit(
            tint.premul_alpha(), rect,
            special_flags=pygame.BLEND_PREMULTIPLIED,
        )
    return rect.top



def draw_speech_bubble(surface, x, top_y, full_text, visible_text, progress=1.0):
    if progress <= 0.01:
        return

    ease = 1 - (1 - progress) ** 3
    alpha = int(255 * ease)
    y_offset = int((1.0 - ease) * 24)

    full_surf = font_bubble.render(full_text, True, (25, 25, 35))
    tw, th = full_surf.get_size()
    pad_x, pad_y = 28, 16
    bw, bh = tw + pad_x * 2, th + pad_y * 2

    margin = 14
    bubble_surf = pygame.Surface((bw + margin * 2, bh + 32), pygame.SRCALPHA)

    body_rect = pygame.Rect(margin, 4, bw, bh)
    shadow_rect = pygame.Rect(margin + 4, 9, bw, bh)

    pygame.draw.rect(bubble_surf, (15, 18, 28, int(110 * ease)), shadow_rect, border_radius=14)
    shadow_tail = [
        (margin + bw // 2 - 5, bh + 9),
        (margin + bw // 2 + 13, bh + 9),
        (margin + bw // 2 + 4, bh + 27),
    ]
    pygame.draw.polygon(bubble_surf, (15, 18, 28, int(110 * ease)), shadow_tail)

    tail_points = [
        (margin + bw // 2 - 10, bh + 2),
        (margin + bw // 2 + 10, bh + 2),
        (margin + bw // 2, bh + 20),
    ]
    pygame.draw.polygon(bubble_surf, (252, 252, 255, alpha), tail_points)
    pygame.draw.rect(bubble_surf, (252, 252, 255, alpha), body_rect, border_radius=14)
    pygame.draw.line(
        bubble_surf, (255, 255, 255, alpha), (margin + 12, 7), (margin + bw - 12, 7), 2
    )
    pygame.draw.rect(bubble_surf, (35, 38, 52, alpha), body_rect, 3, border_radius=14)
    pygame.draw.lines(
        bubble_surf,
        (35, 38, 52, alpha),
        False,
        [tail_points[0], tail_points[2], tail_points[1]],
        3,
    )

    if visible_text:
        vis_surf = font_bubble.render(visible_text, True, (25, 25, 35))
        vis_surf.set_alpha(alpha)
        bubble_surf.blit(vis_surf, (margin + pad_x, 4 + pad_y))

    bx = int(x - (bw + margin * 2) // 2)
    by = int(top_y - bh - 30 + y_offset)
    surface.blit(bubble_surf, (bx, by))


def draw_exclamation_mark(surface, x, top_y, alpha=255):
    if alpha <= 0:
        return
    surf = pygame.Surface((48, 68), pygame.SRCALPHA)
    pygame.draw.rect(surf, (20, 20, 28, alpha), (16, 4, 16, 36), border_radius=4)
    pygame.draw.rect(surf, (*SURPRISE_RED, alpha), (19, 7, 10, 30), border_radius=3)
    pygame.draw.rect(surf, (20, 20, 28, alpha), (16, 46, 16, 16), border_radius=4)
    pygame.draw.rect(surf, (*SURPRISE_RED, alpha), (19, 49, 10, 10), border_radius=3)
    surface.blit(surf, surf.get_rect(midbottom=(int(x), int(top_y - 12))))


# 투명 검은 표면 대신 화면의 RGB를 직접 어둡게 처리
def draw_fade_overlay(surface, alpha):
    opacity = max(0, min(255, int(alpha)))
    if opacity == 0:
        return
    brightness = 255 - opacity
    surface.fill(
        (brightness, brightness, brightness),
        special_flags=pygame.BLEND_RGB_MULT,
    )
    surface.fill(
        tuple(round(channel * opacity / 255) for channel in BLACK),
        special_flags=pygame.BLEND_RGB_ADD,
    )



# 날씨 및 특수 연출 클래스

class WindowWeatherEffect:
    """교실 창문 2곳의 비 & 번개 애니메이션"""

    def __init__(self, window_rects):
        self.windows = [pygame.Rect(r) for r in window_rects]
        self.raindrops = [
            [
                {
                    "x": random.uniform(0, rect.width),
                    "y": random.uniform(0, rect.height),
                    "speed": random.uniform(420, 620),
                    "length": random.uniform(14, 24),
                }
                for _ in range(45)
            ]
            for rect in self.windows
        ]
        self.lightning_timer = random.uniform(8.0, 10.0)
        self.flash_alpha = 0.0
        self.bolt_points = []
        self.active_bolt_win = 0

    def _generate_bolt(self, rect):
        curr_x = random.uniform(rect.width * 0.25, rect.width * 0.75)
        curr_y = 0.0
        pts = [(curr_x, curr_y)]
        while curr_y < rect.height:
            curr_y += random.uniform(22, 42)
            curr_x = max(10, min(rect.width - 10, curr_x + random.uniform(-22, 22)))
            pts.append((curr_x, min(rect.height, curr_y)))
        return pts

    def update(self, dt):
        for idx, rect in enumerate(self.windows):
            for drop in self.raindrops[idx]:
                drop["y"] += drop["speed"] * dt
                drop["x"] -= drop["speed"] * 0.22 * dt
                if drop["y"] > rect.height:
                    drop["y"] = random.uniform(-20, 0)
                    drop["x"] = random.uniform(0, rect.width + 30)
                if drop["x"] < 0:
                    drop["x"] += rect.width

        self.lightning_timer -= dt
        if self.lightning_timer <= 0:
            self.flash_alpha = 230.0
            self.active_bolt_win = random.randint(0, len(self.windows) - 1)
            self.bolt_points = self._generate_bolt(self.windows[self.active_bolt_win])
            self.lightning_timer = random.uniform(8.0, 10.0)
            if SFX["thunder"] is not None:
                SFX["thunder"].play()

        if self.flash_alpha > 0:
            self.flash_alpha = max(0.0, self.flash_alpha - 480 * dt)

    def draw(self, surface):
        for idx, rect in enumerate(self.windows):
            win_surf = pygame.Surface((rect.width, rect.height), pygame.SRCALPHA)
            win_surf.fill((25, 35, 55, 55))

            if self.flash_alpha > 0:
                win_surf.fill((235, 245, 255, int(self.flash_alpha)))
                if idx == self.active_bolt_win and len(self.bolt_points) > 1:
                    bolt_alpha = int(min(255, self.flash_alpha * 1.2))
                    pygame.draw.lines(
                        win_surf, (255, 255, 255, bolt_alpha), False, self.bolt_points, 3
                    )

            for drop in self.raindrops[idx]:
                x1, y1 = drop["x"], drop["y"]
                pygame.draw.line(
                    win_surf,
                    (195, 220, 245, 165),
                    (x1, y1),
                    (x1 + drop["length"] * 0.22, y1 - drop["length"]),
                    2,
                )
            surface.blit(win_surf, rect.topleft)


class RooftopWeatherEffect:
    """옥상 전체 화면 비 & 번개 애니메이션"""

    def __init__(self, drop_count=140):
        self.drops = [
            {
                "x": random.uniform(0, WIDTH),
                "y": random.uniform(0, HEIGHT),
                "speed": random.uniform(650, 920),
                "length": random.uniform(18, 32),
            }
            for _ in range(drop_count)
        ]
        self.lightning_timer = random.uniform(8.0, 10.0)
        self.flash_alpha = 0.0
        self.bolt_points = []

    def _generate_bolt(self):
        curr_x = random.uniform(WIDTH * 0.2, WIDTH * 0.8)
        curr_y = 0.0
        pts = [(curr_x, curr_y)]
        while curr_y < HEIGHT * 0.65:
            curr_y += random.uniform(35, 65)
            curr_x = max(50, min(WIDTH - 50, curr_x + random.uniform(-45, 45)))
            pts.append((curr_x, curr_y))
        return pts

    def update(self, dt):
        for drop in self.drops:
            drop["y"] += drop["speed"] * dt
            drop["x"] -= drop["speed"] * 0.25 * dt
            if drop["y"] > HEIGHT:
                drop["y"] = random.uniform(-30, 0)
                drop["x"] = random.uniform(0, WIDTH + 80)
            if drop["x"] < 0:
                drop["x"] += WIDTH

        self.lightning_timer -= dt
        if self.lightning_timer <= 0:
            self.flash_alpha = 210.0
            self.bolt_points = self._generate_bolt()
            self.lightning_timer = random.uniform(8.0, 10.0)
            if SFX["thunder"] is not None:
                SFX["thunder"].play()

        if self.flash_alpha > 0:
            self.flash_alpha = max(0.0, self.flash_alpha - 480 * dt)

    def draw(self, surface):
        weather_surf = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        if self.flash_alpha > 0:
            weather_surf.fill((235, 245, 255, int(self.flash_alpha * 0.55)))
            if len(self.bolt_points) > 1:
                bolt_alpha = int(min(255, self.flash_alpha * 1.2))
                pygame.draw.lines(
                    weather_surf, (255, 255, 255, bolt_alpha), False, self.bolt_points, 4
                )

        for drop in self.drops:
            x1, y1 = drop["x"], drop["y"]
            pygame.draw.line(
                weather_surf,
                (195, 220, 245, 135),
                (x1, y1),
                (x1 + drop["length"] * 0.25, y1 - drop["length"]),
                2,
            )
        surface.blit(weather_surf, (0, 0))


class KrobusShadowEntity:
    """스타듀밸리 크로버스풍 그림자 정령 연출"""

    def __init__(self):
        self.active = False
        self.arrived = False
        self.timer = 0.0
        self.start_pos = [0.0, 0.0]
        self.target_pos = [669.0, 579.0]
        self.pos = [0.0, 0.0]
        self.particles = []

    def spawn(self, origin_x, origin_y):
        if self.active:
            return
        self.active = True
        self.arrived = False
        self.timer = 0.0
        self.start_pos = [float(origin_x), float(origin_y)]
        self.pos = [float(origin_x), float(origin_y)]
        self.particles = []

    def update(self, dt):
        if not self.active:
            return
        self.timer += dt

        move_duration = 1.1
        if self.timer < move_duration:
            t = self.timer / move_duration
            ease = 1 - (1 - t) ** 3
            self.pos[0] = self.start_pos[0] + (self.target_pos[0] - self.start_pos[0]) * ease
            self.pos[1] = self.start_pos[1] + (self.target_pos[1] - self.start_pos[1]) * ease
        else:
            self.pos[0] = self.target_pos[0]
            self.pos[1] = self.target_pos[1] + math.sin(self.timer * 3.5) * 7.0
            self.arrived = True

        if len(self.particles) < 32:
            self.particles.append(
                {
                    "x": self.pos[0] + random.uniform(-26, 26),
                    "y": self.pos[1] + random.uniform(-20, 45),
                    "vx": random.uniform(-18, 18),
                    "vy": random.uniform(-55, -20),
                    "r": random.uniform(5, 13),
                    "alpha": random.uniform(140, 210),
                }
            )

        for p in self.particles[:]:
            p["x"] += p["vx"] * dt
            p["y"] += p["vy"] * dt
            p["alpha"] -= 140 * dt
            if p["alpha"] <= 0:
                self.particles.remove(p)

    def draw(self, surface, offset_x=0, offset_y=0):
        if not self.active:
            return 0

        scale = min(1.0, self.timer / 0.55)
        alpha = int(245 * scale)
        cx = int(self.pos[0] + offset_x)
        cy = int(self.pos[1] + offset_y)

        ent_w, ent_h = 140, 190
        surf = pygame.Surface((ent_w, ent_h), pygame.SRCALPHA)
        mid_x = ent_w // 2

        aura_r = int(52 * scale)
        if aura_r > 2:
            pygame.draw.circle(surf, (18, 12, 32, int(90 * scale)), (mid_x, 82), aura_r)

        body_color = (14, 13, 20, alpha)
        outline_color = (45, 38, 68, alpha)

        pygame.draw.ellipse(surf, body_color, (mid_x - 34, 24, 68, 74))

        wave1 = int(math.sin(self.timer * 7.0) * 4)
        wave2 = int(math.cos(self.timer * 6.5) * 4)
        cloak_points = [
            (mid_x - 32, 56),
            (mid_x + 32, 56),
            (mid_x + 44 + wave1, 132),
            (mid_x + 28, 144 + wave2),
            (mid_x + 12, 134 - wave1),
            (mid_x, 146 + wave1),
            (mid_x - 14, 133 + wave2),
            (mid_x - 30, 145 - wave2),
            (mid_x - 44 + wave2, 132),
        ]
        pygame.draw.polygon(surf, body_color, cloak_points)
        pygame.draw.lines(surf, outline_color, False, cloak_points[2:], 2)

        arm_wave = int(math.sin(self.timer * 4.5) * 3)
        pygame.draw.ellipse(surf, body_color, (mid_x - 46, 74 + arm_wave, 18, 28))
        pygame.draw.ellipse(surf, body_color, (mid_x + 28, 74 - arm_wave, 18, 28))

        eye_alpha = int(255 * scale)
        pygame.draw.rect(surf, (250, 250, 255, eye_alpha), (mid_x - 18, 52, 9, 13), border_radius=2)
        pygame.draw.rect(surf, (250, 250, 255, eye_alpha), (mid_x + 9, 52, 9, 13), border_radius=2)
        pygame.draw.rect(surf, (190, 220, 255, int(120 * scale)), (mid_x - 20, 50, 13, 17), border_radius=3)
        pygame.draw.rect(surf, (190, 220, 255, int(120 * scale)), (mid_x + 7, 50, 13, 17), border_radius=3)

        mouth_pts = [
            (mid_x - 14, 74),
            (mid_x - 7, 78),
            (mid_x, 75),
            (mid_x + 7, 78),
            (mid_x + 14, 74),
        ]
        pygame.draw.lines(surf, (245, 245, 255, eye_alpha), False, mouth_pts, 3)

        p_surf = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        for p in self.particles:
            pygame.draw.circle(
                p_surf,
                (14, 12, 22, int(max(0, min(255, p["alpha"])))),
                (int(p["x"] + offset_x), int(p["y"] + offset_y)),
                int(p["r"]),
            )
        surface.blit(p_surf, (0, 0))

        draw_rect = surf.get_rect(center=(cx, cy))
        surface.blit(surf, draw_rect)
        return draw_rect.top



# 장면 1: 교실 괴롭힘 컷신 (구 panel_start.py)

def draw_enter_prompt(surface, alpha_ratio, time_sec):
    if alpha_ratio <= 0.01:
        return

    pulse = 0.85 + 0.15 * math.sin(time_sec * 4.0)
    final_alpha = int(245 * alpha_ratio * pulse)
    box_alpha = int(225 * alpha_ratio)

    banner_w, banner_h = 980, 175
    banner_surf = pygame.Surface((banner_w, banner_h), pygame.SRCALPHA)

    pygame.draw.rect(banner_surf, (16, 18, 26, box_alpha), (0, 0, banner_w, banner_h), border_radius=24)
    pygame.draw.rect(banner_surf, (*ACCENT_GOLD, int(210 * alpha_ratio)), (0, 0, banner_w, banner_h), 2, border_radius=24)

    warn_msg = "게임 중간 중간에 번개 소리가 갑자기 들릴 수 있으니 깜짝 놀람을 조심 하시오"
    warn_text = font_warn.render(warn_msg, True, WARN_RED)
    warn_text.set_alpha(int(255 * alpha_ratio))
    banner_surf.blit(warn_text, warn_text.get_rect(center=(banner_w // 2, 52)))

    key_w, key_h = 148, 42
    msg_text = font_ui.render("enter을 눌러 진행 해주세요", True, WHITE)
    msg_text.set_alpha(final_alpha)

    total_row_w = key_w + 20 + msg_text.get_width()
    row_start_x = (banner_w - total_row_w) // 2
    row_center_y = 118
    key_y = row_center_y - key_h // 2

    pygame.draw.rect(banner_surf, (180, 140, 40, final_alpha), (row_start_x, key_y + 3, key_w, key_h), border_radius=9)
    pygame.draw.rect(banner_surf, (*ACCENT_GOLD, final_alpha), (row_start_x, key_y, key_w, key_h), border_radius=9)

    key_text = font_ui_bold.render("ENTER", True, BLACK)
    key_text.set_alpha(final_alpha)
    banner_surf.blit(key_text, key_text.get_rect(midleft=(row_start_x + 16, row_center_y)))

    icon_x, icon_y = row_start_x + 106, key_y + 13
    pygame.draw.lines(
        banner_surf,
        (*BLACK, final_alpha),
        False,
        [(icon_x + 16, icon_y), (icon_x + 16, icon_y + 11), (icon_x, icon_y + 11)],
        3,
    )
    pygame.draw.polygon(
        banner_surf,
        (*BLACK, final_alpha),
        [(icon_x - 3, icon_y + 11), (icon_x + 5, icon_y + 5), (icon_x + 5, icon_y + 17)],
    )

    banner_surf.blit(msg_text, msg_text.get_rect(midleft=(row_start_x + key_w + 20, row_center_y)))
    surface.blit(banner_surf, banner_surf.get_rect(center=(WIDTH // 2, HEIGHT // 2)))


async def run_panel_1():
    pygame.display.set_caption("내면의 빛 - 오프닝 스토리 (1/3)")
    pygame.mouse.set_visible(True)

    weather = WindowWeatherEffect([(60, 80, 228, 218), (349, 80, 226, 218)])
    dlg = DialogueManager()

    characters = {
        "st1": {"pos": [1026.0, 502.0], "sprite": "st1", "visible": True},
        "st2": {"pos": [526.0, 652.0], "sprite": "st2", "visible": True},
        "st3": {"pos": [1026.0, 752.0], "sprite": "st3", "visible": True},
    }

    step = 0
    state_timer = 0.0
    fade_alpha = 180.0
    prompt_alpha_ratio = 1.0
    prompt_fading = False

    st2_action_phase = "idle"
    st2_anim_timer = 0.0
    hit_triggered = False

    st3_shake = 0
    st3_shake_timer = 0.0
    st3_red_alpha = 0.0
    st3_hit_anim_timer = 0.0
    st3_knockback_start = [1026.0, 752.0]
    st3_knockback_target = [1146.0, 850.0]

    st3_exited = False
    st3_run_timer = 0.0
    run_sfx_playing = False
    opening_sfx_played = False

    while True:
        dt = min(clock.tick(0) / 1000.0, 0.05)
        update_music_fade(dt)
        state_timer += dt
        dlg.update(dt)

        for event in story_events():
            if event.type == pygame.QUIT:
                raise StoryClosed()

            if event.type == pygame.KEYDOWN and event.key == pygame.K_RETURN:
                if step == 0:
                    if dlg.skip_or_ready():
                        step = 1
                        state_timer = 0.0
                        start_rain_bgm()
                elif step == 2:
                    prompt_fading = True
                    step = 3
                    dlg.start("dlg_1")
                elif step == 3:
                    if dlg.skip_or_ready():
                        step = 4
                        dlg.start("dlg_2")
                elif step == 4:
                    if dlg.skip_or_ready():
                        step = 5
                        dlg.start("dlg_1")
                elif step == 5:
                    if dlg.skip_or_ready():
                        step = 6
                        state_timer = 0.0
                        st2_action_phase = "walking"
                        st2_anim_timer = 0.0
                        if SFX["walk"] is not None:
                            SFX["walk"].play(loops=-1)
                elif step == 7 and st3_exited:
                    if dlg.skip_or_ready():
                        step = 8
                        fade_music(1800)

        if 1 <= step <= 8:
            weather.update(dt)

        if step == 0:
            if not opening_sfx_played:
                opening_sfx_played = True
                dlg.start("dlg_3")
            if dlg.finished:
                if state_timer >= 1.0:
                    step = 1
                    state_timer = 0.0
                    start_rain_bgm()
            else:
                state_timer = 0.0

        elif step == 1:
            fade_alpha -= 600 * dt
            if fade_alpha <= 0:
                fade_alpha = 0.0
                step = 2
                state_timer = 0.0

        if prompt_fading and prompt_alpha_ratio > 0:
            prompt_alpha_ratio = max(0.0, prompt_alpha_ratio - 1.2 * dt)

        if step == 6:
            st2_anim_timer += dt

            if st2_action_phase == "walking":
                target_x = characters["st3"]["pos"][0] - 85
                target_y = characters["st3"]["pos"][1]
                ax, ay = characters["st2"]["pos"]
                dx, dy = target_x - ax, target_y - ay
                dist = math.hypot(dx, dy)

                if dist > 6:
                    characters["st2"]["pos"][0] += (dx / dist) * min(dist, 340 * dt)
                    characters["st2"]["pos"][1] += (dy / dist) * min(dist, 340 * dt)
                    walk_frame = int(st2_anim_timer / 0.16) % 2
                    characters["st2"]["sprite"] = "st2_w1" if walk_frame == 0 else "st2_w2"
                else:
                    if SFX["walk"] is not None:
                        SFX["walk"].stop()
                    st2_action_phase = "attacking"
                    st2_anim_timer = 0.0

            elif st2_action_phase == "attacking":
                if st2_anim_timer < 0.22:
                    characters["st2"]["sprite"] = "st2_att1"
                elif st2_anim_timer < 0.48:
                    characters["st2"]["sprite"] = "st2_att2"
                    if not hit_triggered:
                        hit_triggered = True
                        if SFX["att"] is not None:
                            SFX["att"].play()
                        st3_shake_timer = 0.35
                        st3_red_alpha = 210.0
                        st3_hit_anim_timer = 0.001
                        st3_knockback_start = list(characters["st3"]["pos"])
                else:
                    characters["st2"]["sprite"] = "st2"
                    st2_action_phase = "done"

            if hit_triggered:
                st3_hit_anim_timer += dt
                frame_duration = 0.16
                hit_idx = min(9, int(st3_hit_anim_timer / frame_duration) + 1)
                characters["st3"]["sprite"] = f"st3_hit{hit_idx}"

                kb_progress = min(1.0, st3_hit_anim_timer / 0.45)
                kb_ease = 1 - (1 - kb_progress) ** 3
                characters["st3"]["pos"][0] = (
                    st3_knockback_start[0] + (st3_knockback_target[0] - st3_knockback_start[0]) * kb_ease
                )
                characters["st3"]["pos"][1] = (
                    st3_knockback_start[1] + (st3_knockback_target[1] - st3_knockback_start[1]) * kb_ease
                )

                if st2_action_phase == "done" and st3_hit_anim_timer >= frame_duration * 9 + 0.15:
                    step = 7
                    st3_run_timer = 0.0
                    if SFX["run"] is not None:
                        SFX["run"].play(loops=-1)
                        run_sfx_playing = True

            if st3_shake_timer > 0:
                st3_shake_timer -= dt
                st3_shake = random.randint(-12, 12)
            else:
                st3_shake = 0

            if st3_red_alpha > 0:
                st3_red_alpha = max(0.0, st3_red_alpha - 360 * dt)

        elif step == 7:
            if not st3_exited:
                st3_run_timer += dt
                run_frame = int(st3_run_timer / 0.14) % 2
                characters["st3"]["sprite"] = "st3_d_1" if run_frame == 0 else "st3_d_2"
                characters["st3"]["pos"][1] += 520 * dt

                if characters["st3"]["pos"][1] > HEIGHT + 160:
                    characters["st3"]["visible"] = False
                    st3_exited = True
                    if run_sfx_playing and SFX["run"] is not None:
                        SFX["run"].stop()
                        run_sfx_playing = False
                    dlg.start("dlg_1")

        elif step == 8:
            fade_alpha += 600 * dt
            if fade_alpha >= 255:
                stop_effects()
                stop_music()
                return

        # --- 화면 그리기 ---
        if step == 0:
            screen.fill(BLACK)
            full_intro = "어느 한 학교에서 오늘도 괴롭힘을 당하는 학생이 있습니다"
            vis_intro = dlg.get_visible_text(full_intro, interval=0.065)
            intro_text = font_title.render(vis_intro, True, WHITE)
            screen.blit(intro_text, intro_text.get_rect(center=(WIDTH // 2, HEIGHT // 2)))

        elif 1 <= step <= 8:
            if BG_IMAGES["panel_1"] is not None:
                screen.blit(BG_IMAGES["panel_1"], (0, 0))
            weather.draw(screen)

            char_top_y = {}
            for key, data in sorted(characters.items(), key=lambda item: item[1]["pos"][1]):
                if not data["visible"]:
                    continue
                shake = st3_shake if key == "st3" else 0
                red_tint = st3_red_alpha if key == "st3" else 0
                char_top_y[key] = draw_character(
                    screen, P1_SPRITES, data["sprite"], data["pos"][0], data["pos"][1], offset_x=shake, red_tint_alpha=red_tint
                )

            if step == 3:
                msg = "더럽게 못생겼네"
                draw_speech_bubble(
                    screen, characters["st1"]["pos"][0], char_top_y["st1"], msg, dlg.get_visible_text(msg), dlg.bubble_progress
                )
            elif step == 4:
                msg = "내말이~ㅋ"
                draw_speech_bubble(
                    screen, characters["st2"]["pos"][0], char_top_y["st2"], msg, dlg.get_visible_text(msg), dlg.bubble_progress
                )
            elif step == 5:
                msg = "그냥 나가 죽어라 못생긴게"
                draw_speech_bubble(
                    screen, characters["st1"]["pos"][0], char_top_y["st1"], msg, dlg.get_visible_text(msg), dlg.bubble_progress
                )
            elif step >= 7 and st3_exited:
                msg = "에휴"
                vis_msg = dlg.get_visible_text(msg)
                for key in ("st1", "st2"):
                    draw_speech_bubble(
                        screen, characters[key]["pos"][0], char_top_y[key], msg, vis_msg, dlg.bubble_progress
                    )

            if step >= 2 and prompt_alpha_ratio > 0:
                draw_enter_prompt(screen, prompt_alpha_ratio, state_timer)

            draw_fade_overlay(screen, fade_alpha)

        present_scene()
        await asyncio.sleep(0)


# 장면 2: 복도 추격 컷신 (구 panel_2.py)

async def run_panel_2():
    pygame.display.set_caption("내면의 빛 - 두 번째 컷 (2/3)")
    pygame.mouse.set_visible(True)

    dlg = DialogueManager()

    st3_start_x = 43.5
    st3_y = 604.0
    st3_end_x = float(WIDTH + 120)
    st3_quarter_x = st3_start_x + (st3_end_x - st3_start_x) * 0.25

    st3_pos = [st3_start_x, st3_y]
    st3_sprite = "st3_run_1"
    st3_visible = True
    st3_moving = True
    st3_run_timer = 0.0
    st3_speed = 340.0

    hero_pos = [957.5, 985.5]
    hero_visible = False
    hero_sprite = "hero_cut_stop"
    hero_appear_timer = 0.0
    hero_jump_offset_y = 0.0
    hero_jump_timer = -1.0
    exclaim_timer = 0.0
    surprise_triggered = False

    hero_chase_phase = "idle"
    hero_chase_timer = 0.0
    hero_chase_speed = 360.0

    run_sfx_playing = False
    outro_run_channel_1 = None
    outro_run_channel_2 = None

    dialogue_step = 0
    outro_phase = 0
    outro_timer = 0.0
    outro_second_run_started = False
    outro_text_done_timer = 0.0
    outro_text_fade_alpha = 100.0
    fade_alpha = 255.0

    def set_run_sound(should_play):
        nonlocal run_sfx_playing
        if SFX["run"] is None:
            return
        if should_play and not run_sfx_playing:
            SFX["run"].play(loops=-1)
            run_sfx_playing = True
        elif not should_play and run_sfx_playing:
            SFX["run"].stop()
            run_sfx_playing = False

    while True:
        dt = min(clock.tick(0) / 1000.0, 0.05)
        update_music_fade(dt)
        dlg.update(dt)

        for event in story_events():
            if event.type == pygame.QUIT:
                raise StoryClosed()

            if event.type == pygame.KEYDOWN and event.key == pygame.K_RETURN and outro_phase == 0:
                if dialogue_step == 1:
                    if dlg.skip_or_ready():
                        dialogue_step = 2
                        dlg.start("dlg_3")
                elif dialogue_step == 2:
                    if dlg.skip_or_ready():
                        dialogue_step = 3
                        if st3_visible:
                            st3_moving = True

        if fade_alpha > 0 and outro_phase == 0:
            fade_alpha = max(0.0, fade_alpha - 600 * dt)

        if outro_phase == 0:
            if st3_visible and st3_moving:
                st3_run_timer += dt
                run_frame = int(st3_run_timer / 0.14) % 2
                st3_sprite = "st3_run_1" if run_frame == 0 else "st3_run_2"
                st3_pos[0] += st3_speed * dt

                if not hero_visible and st3_pos[0] >= st3_quarter_x:
                    hero_visible = True
                    hero_appear_timer = 0.0

                if st3_pos[0] > st3_end_x:
                    st3_visible = False
                    st3_moving = False
                    if hero_visible and hero_chase_phase == "idle":
                        hero_chase_phase = "move_up"
                        hero_chase_timer = 0.0

            if hero_visible and hero_chase_phase == "idle":
                hero_appear_timer += dt

                if hero_appear_timer >= 0.45 and not surprise_triggered:
                    surprise_triggered = True
                    hero_sprite = "hero_cut_surprise_stop"
                    hero_jump_timer = 0.0
                    exclaim_timer = 0.85
                    if SFX["surprise"] is not None:
                        SFX["surprise"].play()

                if hero_appear_timer >= 0.56 and dialogue_step == 0:
                    dialogue_step = 1
                    st3_moving = False
                    dlg.start("dlg_3")

                if hero_jump_timer >= 0.0:
                    hero_jump_timer += dt
                    jump_duration = 0.36
                    if hero_jump_timer <= jump_duration:
                        hero_jump_offset_y = -math.sin((hero_jump_timer / jump_duration) * math.pi) * 38.0
                    else:
                        hero_jump_offset_y = 0.0
                        hero_jump_timer = -1.0

                if exclaim_timer > 0:
                    exclaim_timer = max(0.0, exclaim_timer - dt)

            if hero_visible and hero_chase_phase in ("move_up", "move_right"):
                hero_chase_timer += dt
                chase_frame = int(hero_chase_timer / 0.14) % 2

                if hero_chase_phase == "move_up":
                    hero_sprite = "hero_cut_surprise_up1" if chase_frame == 0 else "hero_cut_surprise_up2"
                    hero_pos[1] -= hero_chase_speed * dt
                    if hero_pos[1] <= st3_y:
                        hero_pos[1] = st3_y
                        hero_chase_phase = "move_right"
                        hero_chase_timer = 0.0

                elif hero_chase_phase == "move_right":
                    hero_sprite = "hero_cut_surprise_walk1" if chase_frame == 0 else "hero_cut_surprise_walk2"
                    hero_pos[0] += hero_chase_speed * dt
                    if hero_pos[0] > st3_end_x:
                        hero_visible = False
                        hero_chase_phase = "exited"
                        set_run_sound(False)

                        outro_phase = 1
                        outro_timer = 0.0
                        outro_second_run_started = False
                        dlg.start("dlg_2")
                        if SFX["run"] is not None:
                            outro_run_channel_1 = SFX["run"].play(loops=-1)

            is_anyone_running = (st3_visible and st3_moving) or (
                hero_visible and hero_chase_phase in ("move_up", "move_right")
            )
            set_run_sound(is_anyone_running)

        elif outro_phase == 1:
            outro_timer += dt
            if outro_timer >= 1.0 and not outro_second_run_started:
                outro_second_run_started = True
                if SFX["run"] is not None:
                    outro_run_channel_2 = SFX["run"].play(loops=-1)

            if dlg.finished:
                outro_text_done_timer += dt
                if outro_text_done_timer >= 1.0:
                    outro_phase = 2
                    if outro_run_channel_1 is not None:
                        outro_run_channel_1.fadeout(1200)
                    if outro_run_channel_2 is not None:
                        outro_run_channel_2.fadeout(1200)

        elif outro_phase == 2:
            outro_text_fade_alpha = max(0.0, outro_text_fade_alpha - 850 * dt)
            if outro_text_fade_alpha <= 0.0:
                stop_effects()
                return

        # --- 화면 그리기 ---
        if outro_phase == 0:
            if BG_IMAGES["panel_2"] is not None:
                screen.blit(BG_IMAGES["panel_2"], (0, 0))
            else:
                screen.fill((30, 34, 46))

            if st3_visible:
                draw_character(screen, P23_SPRITES, st3_sprite, st3_pos[0], st3_pos[1])

            if hero_visible:
                hero_top_y = draw_character(
                    screen, P23_SPRITES, hero_sprite, hero_pos[0], hero_pos[1], offset_y=hero_jump_offset_y
                )

                if exclaim_timer > 0 and hero_chase_phase == "idle":
                    exclaim_alpha = int(min(255, (exclaim_timer / 0.25) * 255))
                    draw_exclamation_mark(screen, hero_pos[0], hero_top_y, alpha=exclaim_alpha)

                if dialogue_step == 1 and hero_chase_phase == "idle":
                    msg = "너 왜 울어??"
                    draw_speech_bubble(
                        screen, hero_pos[0], hero_top_y, msg, dlg.get_visible_text(msg), dlg.bubble_progress
                    )
                elif dialogue_step == 2 and hero_chase_phase == "idle":
                    msg = "어디가??"
                    draw_speech_bubble(
                        screen, hero_pos[0], hero_top_y, msg, dlg.get_visible_text(msg), dlg.bubble_progress
                    )

            draw_fade_overlay(screen, fade_alpha)

        else:
            screen.fill(BLACK)
            full_outro_msg = "그렇게 남학생은 여학생이 걱정 되어 옥상에 따라가게 되었다"
            vis_outro_msg = dlg.get_visible_text(full_outro_msg, interval=0.055)
            outro_surf = font_title.render(vis_outro_msg, True, WHITE)
            outro_surf.set_alpha(int(outro_text_fade_alpha))
            screen.blit(outro_surf, outro_surf.get_rect(center=(WIDTH // 2, HEIGHT // 2)))

        present_scene()
        await asyncio.sleep(0)



# 장면 3: 옥상 클라이맥스 컷신 (구 panel_3.py)

def draw_pulsing_heart(surface, cx, cy, timer):
    appear = min(1.0, timer / 0.35)
    beat = 1.0 + 0.14 * math.sin(timer * 14.0)
    scale = appear * beat

    vib_x = math.sin(timer * 55.0) * 4.5
    vib_y = math.cos(timer * 48.0) * 3.0

    size = int(130 * scale)
    if size < 10:
        return

    heart_surf = pygame.Surface((size, size), pygame.SRCALPHA)
    mid = size // 2

    glow_r = int(mid * 0.92)
    pygame.draw.circle(heart_surf, (255, 110, 145, 75), (mid, mid), glow_r)
    pygame.draw.circle(heart_surf, (255, 220, 140, 95), (mid, mid), int(glow_r * 0.68))

    pts = []
    for deg in range(0, 360, 6):
        rad = math.radians(deg)
        hx = 16 * (math.sin(rad) ** 3)
        hy = -(13 * math.cos(rad) - 5 * math.cos(2 * rad) - 2 * math.cos(3 * rad) - math.cos(4 * rad))
        pts.append((mid + hx * (size * 0.023), mid + hy * (size * 0.023) - (size * 0.03)))

    if len(pts) > 2:
        pygame.draw.polygon(heart_surf, (255, 55, 95, 245), pts)
        pygame.draw.polygon(heart_surf, (255, 235, 240, 255), pts, 3)
        hl_x, hl_y = int(mid - size * 0.14), int(mid - size * 0.14)
        pygame.draw.circle(heart_surf, (255, 255, 255, 210), (hl_x, hl_y), max(2, int(size * 0.055)))

    rect = heart_surf.get_rect(center=(int(cx + vib_x), int(cy + vib_y)))
    surface.blit(heart_surf, rect)


def get_choice_rects(hero_x, hero_top_y):
    btn_w, btn_h, gap = 128, 54, 24
    start_x = int(hero_x - (btn_w * 2 + gap) // 2)
    btn_y = int(hero_top_y - btn_h - 28)
    return (
        pygame.Rect(start_x, btn_y, btn_w, btn_h),
        pygame.Rect(start_x + btn_w + gap, btn_y, btn_w, btn_h),
    )


def draw_choice_buttons(surface, accept_rect, reject_rect, mouse_pos, reject_shake_x=0):
    acc_bg = (50, 195, 115) if accept_rect.collidepoint(mouse_pos) else (35, 160, 95)
    pygame.draw.rect(surface, (15, 20, 28), accept_rect.move(3, 4), border_radius=12)
    pygame.draw.rect(surface, acc_bg, accept_rect, border_radius=12)
    pygame.draw.rect(surface, WHITE, accept_rect, 3, border_radius=12)
    acc_txt = font_btn.render("수락", True, WHITE)
    surface.blit(acc_txt, acc_txt.get_rect(center=accept_rect.center))

    rej_draw_rect = reject_rect.move(reject_shake_x, 0)
    rej_bg = (210, 65, 65) if reject_rect.collidepoint(mouse_pos) else (165, 50, 55)
    pygame.draw.rect(surface, (15, 20, 28), rej_draw_rect.move(3, 4), border_radius=12)
    pygame.draw.rect(surface, rej_bg, rej_draw_rect, border_radius=12)
    pygame.draw.rect(surface, WHITE, rej_draw_rect, 3, border_radius=12)
    rej_txt = font_btn.render("거절", True, WHITE)
    surface.blit(rej_txt, rej_txt.get_rect(center=rej_draw_rect.center))


async def run_panel_3():
    pygame.display.set_caption("내면의 빛 - 세 번째 컷 (3/3)")
    pygame.mouse.set_visible(True)
    start_rain_bgm()

    rooftop_weather = RooftopWeatherEffect()
    krobus_shadow = KrobusShadowEntity()
    dlg = DialogueManager()

    start_x, start_y = 1356.5, 442.5
    target_y = 670.0
    st3_target_x = 500.0
    hero_target_x = 1050.0

    st3_pos = [start_x, start_y]
    st3_sprite = "st3_d_1"
    st3_phase = "move_down"
    st3_anim_timer = 0.0
    st3_speed = 320.0

    hero_pos = [start_x, start_y]
    hero_sprite = "hero_cut_surprise_stop"
    hero_phase = "hidden"
    hero_anim_timer = 0.0
    hero_speed = 340.0
    hero_att_timer = 0.0

    hero_surprised_done = False
    hero_jump_timer = -1.0
    hero_jump_offset_y = 0.0
    hero_exclaim_timer = 0.0

    st3_run_channel = None
    hero_run_channel = None

    def update_individual_run_sounds(st3_running, hero_running):
        nonlocal st3_run_channel, hero_run_channel
        if SFX["run"] is None:
            return
        if st3_running:
            if st3_run_channel is None or not st3_run_channel.get_busy():
                st3_run_channel = SFX["run"].play(loops=-1)
        elif st3_run_channel is not None and st3_run_channel.get_busy():
            st3_run_channel.stop()
            st3_run_channel = None

        if hero_running:
            if hero_run_channel is None or not hero_run_channel.get_busy():
                hero_run_channel = SFX["run"].play(loops=-1)
        elif hero_run_channel is not None and hero_run_channel.get_busy():
            hero_run_channel.stop()
            hero_run_channel = None

    bat_active = False
    bat_pos = [1041.0, 666.0]
    bat_angle = 0.0
    bat_speed = 390.0

    st3_hit_triggered = False
    st3_hit_timer = 0.0
    st3_knockback_start_x = 500.0
    st3_knockback_target_x = 435.0
    st3_red_tint = 0.0

    screen_shake_timer = 0.0
    screen_red_flash_alpha = 0.0

    dialogue_step = 0
    heart_active = False
    heart_timer = 0.0
    ending_timer = 0.0
    ending_duration = 0.65
    fade_alpha = 0.0

    while True:
        dt = min(clock.tick(0) / 1000.0, 0.05)
        update_music_fade(dt)
        dlg.update(dt)

        hero_top_y = hero_pos[1] - FIXED_CHAR_SIZE[1] // 2 + hero_jump_offset_y

        for event in story_events():
            if event.type == pygame.QUIT:
                raise StoryClosed()

            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and dialogue_step == 7:
                accept_rect, _ = get_choice_rects(hero_pos[0], hero_top_y)
                if accept_rect.collidepoint(story_mouse_position(event.pos)):
                    dialogue_step = 8
                    heart_active = True
                    heart_timer = 0.0
                    dlg.start("dlg_1")

            if event.type == pygame.KEYDOWN and event.key == pygame.K_RETURN:
                if dialogue_step == 1:
                    if dlg.skip_or_ready():
                        dialogue_step = 2
                        dlg.start("dlg_2")
                elif dialogue_step == 2:
                    if dlg.skip_or_ready():
                        dialogue_step = 3
                        hero_sprite = "hero_cut_att1"
                        hero_att_timer = 0.0
                        bat_active = True
                        bat_pos = [1041.0, 666.0]
                        bat_angle = 0.0
                        if SFX["att"] is not None:
                            SFX["att"].play()
                        dlg.start("dlg_1")
                elif dialogue_step == 5:
                    if dlg.skip_or_ready():
                        dialogue_step = 6
                        dlg.start("dlg_3")
                elif dialogue_step == 6:
                    if dlg.skip_or_ready():
                        dialogue_step = 7
                elif dialogue_step == 8:
                    if dlg.skip_or_ready():
                        dialogue_step = 9
                        ending_timer = 0.0
                        fade_music(650)

        if fade_alpha > 0:
            fade_alpha = max(0.0, fade_alpha - 600 * dt)

        rooftop_weather.update(dt)

        if st3_phase == "move_down":
            st3_anim_timer += dt
            st3_sprite = "st3_d_1" if (int(st3_anim_timer / 0.14) % 2 == 0) else "st3_d_2"
            st3_pos[1] += st3_speed * dt
            if st3_pos[1] >= target_y:
                st3_pos[1] = target_y
                st3_phase = "move_left"
                st3_anim_timer = 0.0
                hero_phase = "move_down"
                hero_anim_timer = 0.0

        elif st3_phase == "move_left":
            st3_anim_timer += dt
            st3_sprite = "st3_run_3" if (int(st3_anim_timer / 0.14) % 2 == 0) else "st3_run_4"
            st3_pos[0] -= st3_speed * dt
            if st3_pos[0] <= st3_target_x:
                st3_pos[0] = st3_target_x
                st3_phase = "done"
                st3_sprite = "st3_run_3"

        if hero_phase == "move_down":
            hero_anim_timer += dt
            hero_sprite = (
                "hero_cut_surprise_stop" if (int(hero_anim_timer / 0.14) % 2 == 0) else "hero_cut_surprise_stop2"
            )
            hero_pos[1] += hero_speed * dt
            if hero_pos[1] >= target_y:
                hero_pos[1] = target_y
                hero_phase = "move_left"
                hero_sprite = "hero_cut_surprise_walk"
                hero_anim_timer = 0.0

        elif hero_phase == "move_left":
            hero_sprite = "hero_cut_surprise_walk"
            hero_pos[0] -= hero_speed * dt
            if hero_pos[0] <= hero_target_x:
                hero_pos[0] = hero_target_x
                hero_phase = "done"

        update_individual_run_sounds(
            st3_phase in ("move_down", "move_left"),
            hero_phase in ("move_down", "move_left"),
        )

        if st3_phase == "done" and hero_phase == "done" and dialogue_step == 0:
            dialogue_step = 1
            dlg.start("dlg_1")

        if dialogue_step == 3 and not st3_hit_triggered:
            hero_att_timer += dt
            if hero_att_timer >= 0.5:
                hero_sprite = "hero_cut_att2"

        if bat_active:
            bat_angle = (bat_angle + 540 * dt) % 360
            dx = st3_pos[0] - bat_pos[0]
            dy = st3_pos[1] - bat_pos[1]
            dist = math.hypot(dx, dy)

            if dist > 38:
                bat_pos[0] += (dx / dist) * min(dist, bat_speed * dt)
                bat_pos[1] += (dy / dist) * min(dist, bat_speed * dt)
            else:
                bat_active = False
                st3_hit_triggered = True
                st3_hit_timer = 0.0
                st3_knockback_start_x = st3_pos[0]
                st3_knockback_target_x = st3_pos[0] - 65.0
                st3_red_tint = 220.0
                screen_shake_timer = 0.55
                screen_red_flash_alpha = 175.0
                dlg.stop_sfx()
                dialogue_step = 4

        if st3_hit_triggered:
            st3_hit_timer += dt
            kb_prog = min(1.0, st3_hit_timer / 0.25)
            kb_ease = 1 - (1 - kb_prog) ** 3
            st3_pos[0] = st3_knockback_start_x + (st3_knockback_target_x - st3_knockback_start_x) * kb_ease

            if st3_hit_timer >= 0.2:
                st3_sprite = "st3_fall_down"
                krobus_shadow.spawn(st3_pos[0], st3_pos[1])

        krobus_shadow.update(dt)
        if krobus_shadow.arrived and not hero_surprised_done:
            hero_surprised_done = True
            hero_sprite = "hero_cut_surprise_stop"
            hero_jump_timer = 0.0
            hero_exclaim_timer = 0.9
            if SFX["surprise"] is not None:
                SFX["surprise"].play()

        if hero_jump_timer >= 0.0:
            hero_jump_timer += dt
            jump_duration = 0.36
            if hero_jump_timer <= jump_duration:
                hero_jump_offset_y = -math.sin((hero_jump_timer / jump_duration) * math.pi) * 38.0
            else:
                hero_jump_offset_y = 0.0
                hero_jump_timer = -1.0
                if dialogue_step == 4:
                    dialogue_step = 5
                    dlg.start("dlg_3")

        if hero_exclaim_timer > 0:
            hero_exclaim_timer = max(0.0, hero_exclaim_timer - dt)

        if st3_red_tint > 0:
            st3_red_tint = max(0.0, st3_red_tint - 340 * dt)

        shake_x, shake_y = 0, 0
        if screen_shake_timer > 0:
            screen_shake_timer = max(0.0, screen_shake_timer - dt)
            intensity = int(16 * (screen_shake_timer / 0.55))
            shake_x = random.randint(-intensity, intensity)
            shake_y = random.randint(-intensity, intensity)

        if screen_red_flash_alpha > 0:
            screen_red_flash_alpha = max(0.0, screen_red_flash_alpha - 110 * dt)

        reject_btn_shake_x = 0
        if dialogue_step == 7:
            accept_rect, reject_rect = get_choice_rects(hero_pos[0], hero_top_y)
            mx, my = story_mouse_position()
            if reject_rect.collidepoint((mx, my)):
                shake_x += random.randint(-9, 9)
                shake_y += random.randint(-9, 9)
                reject_btn_shake_x = random.randint(-6, 6)

                target_mx, target_my = accept_rect.center
                dx, dy = target_mx - mx, target_my - my
                dist = math.hypot(dx, dy)
                if dist > 2:
                    pull_speed = 240.0 * dt
                    step_x = (dx / dist) * min(dist, pull_speed)
                    step_y = (dy / dist) * min(dist, pull_speed)
                    if abs(step_x) < 1 and dx != 0:
                        step_x = 1 if dx > 0 else -1
                    if abs(step_y) < 1 and dy != 0:
                        step_y = 1 if dy > 0 else -1
                    set_story_mouse_position((int(mx + step_x), int(my + step_y)))

        if heart_active:
            heart_timer += dt

        if dialogue_step == 9:
            ending_timer += dt
            if ending_timer >= ending_duration:
                return

        # --- 화면 그리기 ---
        scene_surf = pygame.Surface((WIDTH, HEIGHT))
        if BG_IMAGES["panel_3"] is not None:
            scene_surf.blit(BG_IMAGES["panel_3"], (shake_x, shake_y))
        else:
            scene_surf.fill((24, 28, 38))

        st3_draw_top_y = draw_character(
            scene_surf,
            P23_SPRITES,
            st3_sprite,
            st3_pos[0],
            st3_pos[1],
            offset_x=shake_x,
            offset_y=shake_y,
            red_tint_alpha=st3_red_tint,
        )

        hero_draw_top_y = hero_pos[1]
        if hero_phase != "hidden":
            hero_draw_top_y = draw_character(
                scene_surf,
                P23_SPRITES,
                hero_sprite,
                hero_pos[0],
                hero_pos[1],
                offset_x=shake_x,
                offset_y=shake_y + hero_jump_offset_y,
            )

        krobus_top_y = krobus_shadow.draw(scene_surf, offset_x=shake_x, offset_y=shake_y)

        if bat_active and BAT_CUT_IMG is not None:
            rotated_bat = pygame.transform.rotate(BAT_CUT_IMG, bat_angle)
            bat_rect = rotated_bat.get_rect(center=(int(bat_pos[0] + shake_x), int(bat_pos[1] + shake_y)))
            scene_surf.blit(rotated_bat, bat_rect)

        if heart_active:
            draw_pulsing_heart(scene_surf, st3_pos[0] + shake_x, st3_pos[1] + shake_y, heart_timer)

        rooftop_weather.draw(scene_surf)

        if screen_red_flash_alpha > 0:
            red_surf = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
            red_surf.fill((225, 30, 30, int(screen_red_flash_alpha)))
            scene_surf.blit(red_surf, (0, 0))

        if hero_exclaim_timer > 0:
            exclaim_alpha = int(min(255, (hero_exclaim_timer / 0.25) * 255))
            draw_exclamation_mark(scene_surf, hero_pos[0] + shake_x, hero_draw_top_y, alpha=exclaim_alpha)

        if dialogue_step == 1:
            msg = "거기 위험해! 제발 이리로 와!"
            draw_speech_bubble(
                scene_surf, hero_pos[0] + shake_x, hero_draw_top_y, msg, dlg.get_visible_text(msg), dlg.bubble_progress
            )
        elif dialogue_step == 2:
            msg = "이제 다 지쳤어..."
            draw_speech_bubble(
                scene_surf, st3_pos[0] + shake_x, st3_draw_top_y, msg, dlg.get_visible_text(msg), dlg.bubble_progress
            )
        elif dialogue_step == 3 and not st3_hit_triggered:
            msg = "안되겠어 미안해 OO아..."
            draw_speech_bubble(
                scene_surf, hero_pos[0] + shake_x, hero_draw_top_y, msg, dlg.get_visible_text(msg), dlg.bubble_progress
            )
        elif dialogue_step == 5:
            msg = "그녀의 마음속 어둠을 밝혀 구해내야 한다"
            draw_speech_bubble(
                scene_surf, krobus_shadow.pos[0] + shake_x, krobus_top_y, msg, dlg.get_visible_text(msg), dlg.bubble_progress
            )
        elif dialogue_step == 6:
            msg = "그녀를 구해줘.."
            draw_speech_bubble(
                scene_surf, krobus_shadow.pos[0] + shake_x, krobus_top_y, msg, dlg.get_visible_text(msg), dlg.bubble_progress
            )
        elif dialogue_step == 7:
            accept_rect, reject_rect = get_choice_rects(hero_pos[0] + shake_x, hero_draw_top_y)
            draw_choice_buttons(
                scene_surf, accept_rect, reject_rect, story_mouse_position(), reject_shake_x=reject_btn_shake_x
            )
        elif dialogue_step == 8:
            msg = "내가 꼭 구할게"
            draw_speech_bubble(
                scene_surf, hero_pos[0] + shake_x, hero_draw_top_y, msg, dlg.get_visible_text(msg), dlg.bubble_progress
            )

        screen.blit(scene_surf, (0, 0))
        if dialogue_step == 9:
            # 확대·회전 없이 같은 구도로 짧게 어두워지며 끝납니다.
            draw_fade_overlay(screen, 255 * min(1.0, ending_timer / ending_duration))

        draw_fade_overlay(screen, fade_alpha)
        present_scene()
        await asyncio.sleep(0)



# 웹에서 같은 Pygame 화면을 사용해 순서대로 재생합니다.
async def play():
    global window
    window = pygame.display.get_surface()
    pygame.mouse.set_visible(True)
    start_button = pygame.Rect(640, 590, 300, 80)
    skip_button = pygame.Rect(980, 590, 300, 80)
    try:
        # 클릭/키 입력 후 시작해서 브라우저의 소리 재생 제한에 대응합니다.
        waiting = True
        while waiting:
            clock.tick(0)
            screen.fill(BLACK)
            title = font_title.render("내면의 빛 · 오프닝 스토리", True, WHITE)
            screen.blit(title, title.get_rect(center=(WIDTH//2, 395)))
            warning = font_warn.render("번개 소리와 화면 번쩍임이 포함되어 있습니다.", True, WARN_RED)
            screen.blit(warning, warning.get_rect(center=(WIDTH//2, 480)))
            for rect, label in ((start_button, "오프닝 시작"), (skip_button, "메뉴로 이동")):
                pygame.draw.rect(screen, (30,65,76), rect, border_radius=14)
                text = font_ui.render(label, True, WHITE)
                screen.blit(text,text.get_rect(center=rect.center))
            for event in story_events():
                if event.type == pygame.QUIT:
                    raise StoryClosed()
                if event.type == pygame.KEYDOWN and event.key in (pygame.K_RETURN, pygame.K_SPACE):
                    if not WEB_AUDIO or not audio_js("window.__openingAudio.pending"):
                        waiting = False
                if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                    point = story_mouse_position(event.pos)
                    if skip_button.collidepoint(point):
                        raise StorySkipped()
                    if start_button.collidepoint(point):
                        if not WEB_AUDIO or not audio_js("window.__openingAudio.pending"):
                            waiting = False
            if WEB_AUDIO and audio_js("window.__openingAudio.pending"):
                text = font_ui.render("소리 준비 중... 잠시 후 시작을 눌러 주세요.", True, WHITE)
                screen.blit(text, text.get_rect(center=(WIDTH//2, 730)))
            present_scene()
            await asyncio.sleep(0)
        clock.tick(0)
        await run_panel_1()
        await run_panel_2()
        await run_panel_3()
        return True
    except StorySkipped:
        return True
    except StoryClosed:
        return False
    finally:
        stop_effects()
        stop_music()
        if WEB_AUDIO:
            audio_js("window.__openingAudio.finish();")
        pygame.mouse.set_visible(True)
        pygame.event.clear()
