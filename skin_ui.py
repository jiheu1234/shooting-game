"""메뉴, 버튼, 강화와 아이템 스킨. 게임 규칙과 충돌 판정은 변경하지 않습니다."""
import json
import pygame as pg
from core import SKILLS, W, H

INK = (235, 238, 232)
MUTED = (156, 177, 184)
GOLD = (250, 211, 133)
TEAL = (113, 228, 200)

# 메뉴의 제목과 부제는 여기서 변경하세요.
MENU_TITLE = 'BULLET DEBT'
MENU_SUBTITLE = '학교 테마 슈팅 서바이벌'


class GameSkin:
    def __init__(self, root):
        self.root = root
        self.cache = {}
        self.icons = {}
        self.buttons = {}
        def load(name):
            return pg.image.load(root / name).convert_alpha()
        background = load('menu_background.png')
        ratio = max(W/background.get_width(), H/background.get_height())
        background = pg.transform.smoothscale(background, (round(background.get_width()*ratio), round(background.get_height()*ratio)))
        self.background = background
        self.background_offset = ((W-background.get_width())//2, (H-background.get_height())//2)
        self.menu_shade = pg.Surface((W,H),pg.SRCALPHA)
        for x in range(W):
            alpha = round(155 * max(0, 1-x/W))
            pg.draw.line(self.menu_shade,(4,12,22,alpha),(x,0),(x,H))
        self.menu_panel = pg.Surface((520,602),pg.SRCALPHA)
        pg.draw.rect(self.menu_panel,(8,18,29,218),self.menu_panel.get_rect(),border_radius=20)
        pg.draw.rect(self.menu_panel,(113,130,136,150),self.menu_panel.get_rect(),1,border_radius=20)
        logo = load('logo.png')
        side=min(logo.get_size())
        logo=logo.subsurface(((logo.get_width()-side)//2,(logo.get_height()-side)//2,side,side))
        self.logo=pg.transform.smoothscale(logo,(96,96))
        mask=pg.Surface((96,96),pg.SRCALPHA);pg.draw.circle(mask,(255,255,255,255),(48,48),47)
        self.logo.blit(mask,(0,0),special_flags=pg.BLEND_RGBA_MULT)
        for style in ('gold','orange','silver'):
            image=load('button_'+style+'.png')
            image.set_colorkey(image.get_at((0,0)))
            self.buttons[style]=image
        crops=json.loads((root/'icon_crops.json').read_text())
        for key in SKILLS:
            image=load('skills/'+key+'.png')
            bounds=pg.Rect(crops[key]).clip(image.get_rect())
            self.icons[key]=pg.transform.scale(image.subsurface(bounds),(96,96))
        self.items={}
        for name,size in [('xp_small',32),('xp_medium',32),('xp_large',32),('medkit',32),('boss_dash',154)]:
            image=load(name+'.png')
            image=image.subsurface(image.get_bounding_rect()).copy()
            ratio=size/max(image.get_size())
            self.items[name]=pg.transform.scale(image,(max(1,round(image.get_width()*ratio)),max(1,round(image.get_height()*ratio))))
        # The supplied dash sprite faces right; reuse its flipped counterpart.
        self.dash_left=pg.transform.flip(self.items['boss_dash'],True,False)

    def draw_button(self, app, label, rect, action, accent=False):
        rect=pg.Rect(rect)
        style='silver' if label=='설정' else 'orange' if label=='다시 시작' else 'gold'
        key=(style,rect.width,rect.height)
        if key not in self.cache:
            source=self.buttons[style]
            # Nine-slice scaling keeps corners and frame thickness consistent.
            target=pg.Surface(rect.size,pg.SRCALPHA)
            sw,sh=source.get_size(); sx=min(32,sw//3);sy=min(28,sh//3)
            dx=min(16,rect.width//3);dy=min(14,rect.height//3)
            xs=(0,sx,sw-sx,sw);ys=(0,sy,sh-sy,sh)
            xd=(0,dx,rect.width-dx,rect.width);yd=(0,dy,rect.height-dy,rect.height)
            for i in range(3):
                for j in range(3):
                    tile=source.subsurface((xs[i],ys[j],xs[i+1]-xs[i],ys[j+1]-ys[j]))
                    target.blit(pg.transform.scale(tile,(xd[i+1]-xd[i],yd[j+1]-yd[j])),(xd[i],yd[j]))
            self.cache[key]=target
        image=self.cache[key]
        if rect.collidepoint(app.mouse):
            image=image.copy();image.fill((24,23,16,0),special_flags=pg.BLEND_RGBA_ADD)
        app.canvas.blit(image,rect)
        font_size=24 if rect.height>=46 else 20
        app.text(label,(rect.centerx+1,rect.centery+2),font_size,(12,15,18),True)
        app.text(label,rect.center,font_size,GOLD if accent else INK,True)
        app.buttons.append((rect,action))

    def draw_title(self, app):
        key = (MENU_TITLE, MENU_SUBTITLE)
        if getattr(self, '_title_key', None) != key:
            self._title_key = key
            self._title_image = self.build_title(str(MENU_TITLE), str(MENU_SUBTITLE))
        app.canvas.blit(self._title_image, (208, 92))

    def title_font(self, size, bold=False):
        font = pg.font.Font(str(self.root.parent / 'fonts/NanumGothic-Regular.ttf'), size)
        font.set_bold(bold)
        return font

    def title_layout(self, title):
        title = ' '.join(title.split()) or '게임 이름 미정'
        width = 344
        for size in (42, 40, 38, 36, 34, 32, 30, 28, 26, 24, 22):
            font = self.title_font(size, True)
            if font.size(title)[0] <= width:
                return font, [title]
            choices = []
            for cut in range(1, len(title)):
                left, right = title[:cut].strip(), title[cut:].strip()
                if not left or not right:
                    continue
                widths = [font.size(left)[0], font.size(right)[0]]
                if max(widths) <= width:
                    word_break = title[cut-1].isspace() or title[cut].isspace() or title[cut-1] in ':·'
                    score = max(widths) + (0 if word_break else 20)
                    choices.append((score, left, right))
            if choices and font.get_linesize()*2 <= 86:
                _, left, right = min(choices)
                return font, [left, right]
        # Unusually long custom titles still fit without truncation.
        font = self.title_font(22, True)
        return font, [title]

    def build_title(self, title, subtitle):
        header = pg.Surface((376, 136), pg.SRCALPHA)
        font, lines = self.title_layout(title)
        y = 4
        for line in lines:
            mask = font.render(line, True, (255,255,255))
            if mask.get_width() > 344:
                mask = pg.transform.smoothscale(mask, (344, mask.get_height()))
            width, height = mask.get_size()
            # Soft glow is rendered once, then reused on every menu frame.
            glow = pg.Surface((width+24, height+24), pg.SRCALPHA)
            color_mask = mask.copy()
            color_mask.fill((62,205,192,255), special_flags=pg.BLEND_RGBA_MULT)
            glow.blit(color_mask,(12,12))
            small = pg.transform.smoothscale(glow,(max(1,glow.get_width()//8),max(1,glow.get_height()//8)))
            glow = pg.transform.smoothscale(small,glow.get_size())
            glow.set_alpha(76)
            header.blit(glow,(4,y-8))
            # Dark outline and offset shadow keep the lettering legible.
            outline = mask.copy()
            outline.fill((4,18,29,255),special_flags=pg.BLEND_RGBA_MULT)
            header.blit(outline,(18,y+5))
            for dx,dy in ((-2,0),(2,0),(0,-2),(0,2),(-1,-1),(1,-1),(-1,1),(1,1)):
                header.blit(outline,(16+dx,y+dy))
            gradient = pg.Surface((width,height),pg.SRCALPHA)
            for row in range(height):
                t = row/max(1,height-1)
                top, bottom = (249,255,252), (126,218,208)
                color = tuple(round(a+(b-a)*t) for a,b in zip(top,bottom))
                pg.draw.line(gradient,(*color,255),(0,row),(width,row))
            gradient.blit(mask,(0,0),special_flags=pg.BLEND_RGBA_MULT)
            header.blit(gradient,(16,y))
            y += min(43, font.get_linesize())
        rule_y = max(65,y+6)
        # Short gold rule and small diamond connect the title and subtitle.
        pg.draw.line(header,(170,135,71),(16,rule_y),(250,rule_y),1)
        pg.draw.line(header,(244,211,145),(16,rule_y),(93,rule_y),2)
        pg.draw.polygon(header,(244,211,145),[(104,rule_y-3),(107,rule_y),(104,rule_y+3),(101,rule_y)])
        subtitle_font = self.title_font(18)
        label = subtitle_font.render(subtitle,True,(232,199,135))
        if label.get_width()>344:
            label=pg.transform.smoothscale(label,(344,label.get_height()))
        header.blit(label,(16,rule_y+12))
        return header

    def draw_menu(self, app):
        app.canvas.blit(self.background,self.background_offset)
        app.canvas.blit(self.menu_shade,(0,0))
        app.canvas.blit(self.menu_panel,(72,58))
        app.canvas.blit(self.logo,(104,94))
        self.draw_title(app)

        items=[
            ('게임 시작' if app.accounts.access_token else '게스트로 게임 시작',app.start),
            ('내 계정 기록' if app.accounts.access_token else '이 기기의 기록',lambda:setattr(app,'page','records')),
            ('설정',app.open_settings),
            ('계정 · 온라인 상태',lambda:setattr(app,'page','account')),
            ('종료',lambda:setattr(app,'running',False)),
        ]
        for i,(label,action) in enumerate(items):
            app.button(label,(132,236+i*70,400,56),action,i==0)
        status=app.accounts.records.status if app.accounts.records else '게스트 · 이 기기의 기록'
        app.text(status,(332,624),16,MUTED,True)

    def icon(self, app, key, position, size=32):
        cache_key=('icon',key,size)
        if cache_key not in self.cache:
            self.cache[cache_key]=pg.transform.scale(self.icons[key],(size,size))
        app.canvas.blit(self.cache[cache_key],position)

    def draw_choices(self, app):
        g=app.g
        app.dim()
        app.text(f'LEVEL {g.level} · 강화 선택',(640,188),36,TEAL,True)
        app.text('전투 일시정지 · 1 / 2 / 3 또는 클릭',(640,235),20,MUTED,True)
        for i,key in enumerate(g.choices):
            x=105+i*365
            app.panel((x,282,340,330))
            self.icon(app,key,(x+122,304),96)
            app.text(SKILLS[key][0],(x+170,426),24,INK,True)
            app.text(f'Lv.{g.skills[key]} → Lv.{g.skills[key]+1}',(x+170,463),20,GOLD,True)
            # Long descriptions wrap instead of running outside the card.
            lines=['']
            for ch in SKILLS[key][1]:
                if app.fonts[16].size(lines[-1]+ch)[0]>300:lines.append('')
                lines[-1]+=ch
            for row,line in enumerate(lines):app.text(line,(x+170,498+row*22),16,MUTED,True)
            app.button(f'{i+1} 선택',(x+30,554,280,44),lambda index=i:g.choose(index),True)

    def draw_orb(self, app, orb):
        variant='xp_small' if orb.xp<50 else 'xp_medium' if orb.xp<100 else 'xp_large'
        size=orb.radius*2+4
        key=(variant,size)
        if key not in self.cache:
            self.cache[key]=pg.transform.scale(self.items[variant],(size,size))
        image=self.cache[key];app.canvas.blit(image,image.get_rect(center=app.screen(orb.p)))

    def draw_medkit(self, app, medkit):
        image=self.items['medkit'];position=app.screen(medkit.p)
        app.canvas.blit(image,image.get_rect(center=position))

    def draw_enemy(self, app, enemy, position):
        if not enemy.boss or app.g.boss_mode!='dash':
            app.enemy_skins.draw(app.canvas,enemy,position,app.g.stage,app.g.time)
            return
        image=self.dash_left if app.g.dash_dir.x<0 else self.items['boss_dash']
        if app.g.time<enemy.hit_until:
            image=image.copy();image.fill((90,85,85,0),special_flags=pg.BLEND_RGBA_ADD)
        app.canvas.blit(image,image.get_rect(center=position))
