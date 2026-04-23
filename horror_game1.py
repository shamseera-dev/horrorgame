"""
╔══════════════════════════════════════╗
║       HAUNTED HOUSE  v2.0            ║
║  Collect all items → Reach the EXIT  ║
╠══════════════════════════════════════╣
║  W / UP       – Move forward         ║
║  S / DOWN     – Move backward        ║
║  A / LEFT     – Turn left            ║
║  D / RIGHT    – Turn right           ║
║  F            – Toggle torch         ║
║  SPACE        – Use cross (repel)    ║
║  ESC          – Quit                 ║
╚══════════════════════════════════════╝

GHOST INVESTIGATION:
  Every time you pick up an item the ghost
  enters INVESTIGATION mode and rushes to
  that spot. Stay out of its sight or flee!
"""

import pygame, math, random, sys, time

# ── Constants ──────────────────────────────────────────────────────────────────
W, H       = 960, 600
HALF_H     = H // 2
FOV        = math.pi / 3
RAYS       = 160
MAX_D      = 22
MAP_W, MAP_H = 18, 14
FPS        = 60

C_BLACK  = (  0,   0,   0)
C_WHITE  = (255, 255, 255)
C_RED    = (210,  30,  30)
C_GREEN  = ( 40, 200,  60)
C_YELLOW = (230, 210,  50)
C_ORANGE = (210, 130,  30)
C_GREY   = ( 80,  80,  90)
C_DKGREY = ( 30,  30,  40)
C_GHOST  = (150, 200, 230)
C_TEAL   = ( 30, 170, 160)
C_EXIT   = ( 50, 230, 100)

WALL_COLS = {
    1: (110,  85,  60),
    2: ( 75,  70,  95),
    3: ( 95,  65,  50),
    4: ( 55,  55,  70),
    5: ( 35,  35,  50),
}

# ── Map  (0=floor 1-5=wall 8=exit-closed 9=exit-open) ────────────────────────
RAW_MAP = [
    "111111111111111111",
    "100000001000000001",
    "100111001011111001",
    "100100001000001001",
    "100100111000001001",
    "100000000000001001",
    "111110000011111001",
    "100000000000000001",
    "100111100011110001",
    "100000100000000001",
    "100000100011110001",
    "100111100000000081",
    "100000000000000001",
    "111111111111111111",
]

EXIT_ROW, EXIT_COL = 11, 16

def build_map():
    return [[int(c) for c in row] for row in RAW_MAP]

GAME_MAP = build_map()

ITEM_DEFS = [
    {"pos": (2.5,  1.5), "name": "Rusty Key",   "col": C_YELLOW},
    {"pos": (7.5,  3.5), "name": "Torn Diary",  "col": C_WHITE },
    {"pos": (2.5,  9.5), "name": "Old Photo",   "col": C_ORANGE},
    {"pos": (14.5, 9.5), "name": "Music Box",   "col": C_TEAL  },
    {"pos": (16.5, 3.5), "name": "Gold Locket", "col": C_YELLOW},
]
TOTAL_ITEMS = len(ITEM_DEFS)

# ── Sound ──────────────────────────────────────────────────────────────────────
class SoundManager:
    def __init__(self):
        pygame.mixer.init(frequency=22050, size=-16, channels=2, buffer=512)
        self.s = {}
        self._mk('step1',    100, 0.10, 0.28, 'noise')
        self._mk('step2',     80, 0.10, 0.28, 'noise')
        self._mk('item',     660, 0.30, 0.55, 'sine')
        self._mk('cross',    330, 0.45, 0.65, 'sine')
        self._mk('torch',    900, 0.06, 0.30, 'sine')
        self._mk('ghost',     70, 0.70, 0.50, 'sweep')
        self._mk('whisper',  140, 1.40, 0.22, 'noise')
        self._mk('alert',    280, 0.50, 0.70, 'square')
        self._mk('jumpscare',180, 0.55, 0.90, 'square', decay=False)
        self._mk('win',      520, 0.90, 0.55, 'sine')
        self._mk('lose',      55, 1.20, 0.75, 'sweep')
        self._mk('heartbeat', 60, 0.18, 0.50, 'sine')

    def _mk(self, name, freq, dur, vol=0.4, wave='sine', decay=True):
        rate = 22050
        n    = int(rate * dur)
        buf  = bytearray(n * 4)
        for i in range(n):
            t   = i / rate
            env = max(0.0, 1 - i/n) if decay else 1.0
            if   wave == 'sine':   v = math.sin(2*math.pi*freq*t)
            elif wave == 'square': v = 1.0 if math.sin(2*math.pi*freq*t)>0 else -1.0
            elif wave == 'noise':  v = random.uniform(-1, 1)
            elif wave == 'sweep':  v = math.sin(2*math.pi*(freq+180*t)*t)
            else:                  v = math.sin(2*math.pi*freq*t)
            s  = max(-32768, min(32767, int(vol*env*32767*v)))
            lo = s & 0xFF
            hi = (s >> 8) & 0xFF
            b  = i * 4
            buf[b]=lo; buf[b+1]=hi; buf[b+2]=lo; buf[b+3]=hi
        self.s[name] = pygame.mixer.Sound(buffer=bytes(buf))

    def play(self, name):
        if name in self.s:
            self.s[name].play()

# ── Player ─────────────────────────────────────────────────────────────────────
class Player:
    def __init__(self):
        self.x        = 2.5
        self.y        = 2.5
        self.angle    = 0.0
        self.spd      = 0.050
        self.rot_spd  = 0.048
        self.torch_on = True
        self.flicker  = 1.0
        self.cross_on = False
        self.cross_t  = 0.0
        self.cross_cd = 0.0
        self.step_t   = 0.0
        self.step_tog = False

    def _wall(self, x, y):
        mx, my = int(x), int(y)
        if 0 <= mx < MAP_W and 0 <= my < MAP_H:
            return GAME_MAP[my][mx] not in (0, 9)
        return True

    def move(self, dx, dy):
        nx, ny = self.x+dx, self.y+dy
        if not self._wall(nx, self.y): self.x = nx
        if not self._wall(self.x, ny): self.y = ny

    def update(self, keys, dt, snd):
        moving = False
        if keys[pygame.K_w] or keys[pygame.K_UP]:
            self.move(math.cos(self.angle)*self.spd, math.sin(self.angle)*self.spd)
            moving = True
        if keys[pygame.K_s] or keys[pygame.K_DOWN]:
            self.move(-math.cos(self.angle)*self.spd, -math.sin(self.angle)*self.spd)
            moving = True
        if keys[pygame.K_a] or keys[pygame.K_LEFT]:
            self.angle -= self.rot_spd
        if keys[pygame.K_d] or keys[pygame.K_RIGHT]:
            self.angle += self.rot_spd

        if moving:
            self.step_t -= dt
            if self.step_t <= 0:
                snd.play('step1' if self.step_tog else 'step2')
                self.step_tog = not self.step_tog
                self.step_t   = 0.32

        self.flicker = (1.0 + random.uniform(-0.07, 0.07)) if self.torch_on else 0.0

        if self.cross_on:
            self.cross_t -= dt
            if self.cross_t <= 0:
                self.cross_on = False
        if self.cross_cd > 0:
            self.cross_cd -= dt

# ── Ghost ──────────────────────────────────────────────────────────────────────
WANDER      = "wander"
INVESTIGATE = "investigate"
CHASE       = "chase"
FLEE        = "flee"

class Ghost:
    def __init__(self):
        self.x          = 15.5
        self.y          = 12.5
        self.spd_base   = 0.014
        self.visible    = False
        self.vis_t      = 3.0
        self.state      = WANDER
        self.target_x   = self.x
        self.target_y   = self.y
        self.wander_ang = random.uniform(0, 2*math.pi)
        self.state_t    = 0.0
        self.whisper_t  = random.uniform(4, 9)

    def investigate(self, tx, ty):
        self.state    = INVESTIGATE
        self.target_x = tx + random.uniform(-0.3, 0.3)
        self.target_y = ty + random.uniform(-0.3, 0.3)
        self.state_t  = 12.0
        self.visible  = True
        self.vis_t    = 7.0

    def repel(self):
        self.state   = FLEE
        self.state_t = 5.0
        self.visible = False

    def dist(self, px, py):
        return math.hypot(self.x-px, self.y-py)

    def _wall(self, x, y):
        mx, my = int(x), int(y)
        if 0 <= mx < MAP_W and 0 <= my < MAP_H:
            return GAME_MAP[my][mx] not in (0, 8, 9)
        return True

    def _toward(self, tx, ty, spd):
        dx = tx-self.x; dy = ty-self.y
        mag = math.hypot(dx,dy)
        if mag < 0.1: return
        nx = self.x+(dx/mag)*spd; ny = self.y+(dy/mag)*spd
        if not self._wall(nx, self.y): self.x = nx
        if not self._wall(self.x, ny): self.y = ny

    def _away(self, fx, fy, spd):
        dx = self.x-fx; dy = self.y-fy
        mag = math.hypot(dx,dy) or 1
        nx = self.x+(dx/mag)*spd; ny = self.y+(dy/mag)*spd
        if not self._wall(nx, self.y): self.x = nx
        if not self._wall(self.x, ny): self.y = ny

    def _wander(self, spd):
        if random.random()<0.018:
            self.wander_ang = random.uniform(0, 2*math.pi)
        nx = self.x+math.cos(self.wander_ang)*spd
        ny = self.y+math.sin(self.wander_ang)*spd
        if self._wall(nx,ny):
            self.wander_ang = random.uniform(0, 2*math.pi)
        else:
            self.x, self.y = nx, ny

    def update(self, player, dt, snd, difficulty):
        spd = self.spd_base*(1+difficulty*0.5)
        d   = self.dist(player.x, player.y)

        if self.state == FLEE:
            self.state_t -= dt
            self._away(player.x, player.y, spd*2.5)
            if self.state_t <= 0: self.state = WANDER

        elif self.state == INVESTIGATE:
            self.state_t -= dt
            if d < 3.5:
                self.state   = CHASE
                self.state_t = 8.0
            else:
                self._toward(self.target_x, self.target_y, spd*1.7)
                if math.hypot(self.x-self.target_x, self.y-self.target_y) < 0.4:
                    self.target_x += random.uniform(-2, 2)
                    self.target_y += random.uniform(-2, 2)
            if self.state_t <= 0: self.state = WANDER

        elif self.state == CHASE:
            self.state_t -= dt
            self._toward(player.x, player.y, spd*1.9)
            if d > 7 or self.state_t <= 0: self.state = WANDER

        else:  # WANDER
            self._wander(spd)
            if d < 4:
                self.state   = CHASE
                self.state_t = 6.0

        # visibility
        self.vis_t -= dt
        if self.vis_t <= 0:
            if self.visible:
                self.visible = False
                self.vis_t = random.uniform(1.5,3.0) if self.state==INVESTIGATE else random.uniform(3.0,9.0)
            else:
                show = (d<6) or (self.state in (CHASE,INVESTIGATE))
                if show or random.random()<0.003*(1+difficulty):
                    self.visible = True
                    self.vis_t   = random.uniform(1.5,4.0)
                else:
                    self.vis_t = random.uniform(3.0,8.0)

        self.whisper_t -= dt
        if self.whisper_t <= 0:
            if d < 7: snd.play('whisper' if self.state!=CHASE else 'ghost')
            self.whisper_t = random.uniform(4,11)/(1+difficulty*0.4)

# ── Raycaster ──────────────────────────────────────────────────────────────────
def _dda(ox, oy, dx, dy):
    if abs(dx)<1e-9: dx=1e-9
    if abs(dy)<1e-9: dy=1e-9
    mx,my = int(ox),int(oy)
    sx = 1 if dx>0 else -1
    sy = 1 if dy>0 else -1
    tmx = ((mx+(1 if dx>0 else 0))-ox)/dx
    tmy = ((my+(1 if dy>0 else 0))-oy)/dy
    dtx,dty = abs(1/dx), abs(1/dy)
    for _ in range(MAX_D*3):
        if tmx<tmy: tmx+=dtx; mx+=sx
        else:       tmy+=dty; my+=sy
        if 0<=mx<MAP_W and 0<=my<MAP_H:
            c = GAME_MAP[my][mx]
            if c!=0:
                return math.hypot(mx-ox+0.5, my-oy+0.5), c
        else: break
    return MAX_D, 1

def cast_scene(player, screen):
    pygame.draw.rect(screen,(18,15,22),(0,0,W,HALF_H))
    pygame.draw.rect(screen,(28,22,18),(0,HALF_H,W,HALF_H))
    ray_a = player.angle-FOV/2
    da    = FOV/RAYS
    sw    = W//RAYS
    zbuf  = []
    for i in range(RAYS):
        ca,sa = math.cos(ray_a), math.sin(ray_a)
        dist,wid = _dda(player.x, player.y, ca, sa)
        corr = max(0.001, dist*math.cos(ray_a-player.angle))
        wh   = min(int(H/corr), H)
        vis  = player.flicker if player.torch_on else 0.22
        shade= max(0,(1-corr/MAX_D))*vis
        base = WALL_COLS.get(wid,(80,80,80))
        col  = tuple(int(c*shade) for c in base)
        pygame.draw.rect(screen, col, (i*sw, HALF_H-wh//2, sw, wh))
        zbuf.append(corr)
        ray_a += da
    return zbuf

def draw_sprite(screen, player, sx, sy, base_col, zbuf, scale=0.5, alpha=220):
    dx   = sx-player.x; dy = sy-player.y
    dist = math.hypot(dx,dy)
    if dist<0.25 or dist>MAX_D: return
    ang = math.atan2(dy,dx)-player.angle
    while ang<-math.pi: ang+=2*math.pi
    while ang> math.pi: ang-=2*math.pi
    if abs(ang)>FOV*0.7: return
    ph  = max(1,int((H/dist)*scale))
    pw  = ph
    scx = int((0.5+ang/FOV)*W)-pw//2
    scy = HALF_H-ph//2
    vis = max(0.05,(player.flicker if player.torch_on else 0.20))
    shade = max(0.05,(1-dist/8))*vis
    surf = pygame.Surface((pw,ph), pygame.SRCALPHA)
    col  = tuple(min(255,int(c*shade)) for c in base_col)+(alpha,)
    surf.fill(col)
    for ci in range(pw):
        xi = scx+ci
        if xi<0 or xi>=W: continue
        ri = xi*RAYS//W
        if 0<=ri<len(zbuf) and zbuf[ri]<dist: continue
        screen.blit(surf.subsurface((ci,0,1,ph)),(xi,scy))

def draw_lighting(screen, player, ghost_near):
    surf = pygame.Surface((W,H), pygame.SRCALPHA)
    if player.torch_on:
        darkness = 148
        radius   = int(240*player.flicker)
    else:
        darkness = 210
        radius   = 0
    surf.fill((0,0,0,darkness))
    if player.torch_on and radius>0:
        cx,cy = W//2,H//2
        for r in range(radius,0,-3):
            a = int(darkness*(r/radius))
            pygame.draw.circle(surf,(0,0,0,a),(cx,cy),r)
    if ghost_near>0:
        tint = pygame.Surface((W,H), pygame.SRCALPHA)
        tint.fill((120,0,0,int(65*ghost_near)))
        screen.blit(tint,(0,0))
    screen.blit(surf,(0,0))

# ── HUD ────────────────────────────────────────────────────────────────────────
def draw_hud(screen, fs, player, items, door_open, ghost):
    # item list panel
    pw = 210; ph2 = 32+TOTAL_ITEMS*26
    panel = pygame.Surface((pw,ph2), pygame.SRCALPHA)
    panel.fill((0,0,0,130))
    screen.blit(panel,(8,8))
    hdr = fs.render("COLLECT ALL ITEMS", True,(160,160,160))
    screen.blit(hdr,(14,12))
    for i,item in enumerate(items):
        col  = C_GREEN if item["collected"] else C_GREY
        mark = "✓" if item["collected"] else "○"
        t    = fs.render(f" {mark} {item['name']}", True, col)
        screen.blit(t,(14, 36+i*26))

    # torch / cross bottom-left
    by = H-70
    tc = C_YELLOW if player.torch_on else C_GREY
    screen.blit(fs.render("[F] Torch  "+("▓▓▓" if player.torch_on else "░░░"),True,tc),(14,by))
    if player.cross_cd>0:
        clbl=f"[SPC] Cross  CD:{player.cross_cd:.1f}s"; cc=C_GREY
    elif player.cross_on:
        clbl="[SPC]  ✝  ACTIVE"; cc=(190,190,255)
    else:
        clbl="[SPC] Cross  READY"; cc=(160,160,240)
    screen.blit(fs.render(clbl,True,cc),(14,by+28))

    # ghost state bottom-right
    sc={"wander":C_GREY,"investigate":C_ORANGE,"chase":C_RED,"flee":C_TEAL}.get(ghost.state,C_GREY)
    sl={"wander":"Ghost: Lurking...","investigate":"⚠  Ghost INVESTIGATING!",
        "chase":"!! Ghost CHASING !!","flee":"Ghost Retreating"}.get(ghost.state,"")
    gt=fs.render(sl,True,sc)
    screen.blit(gt,(W-gt.get_width()-12, H-44))

    # exit prompt
    if door_open:
        pulse=int(175+80*math.sin(time.time()*4))
        dt2=fs.render("★  EXIT IS OPEN  —  Find the green door!  ★",True,(40,pulse,70))
        screen.blit(dt2,(W//2-dt2.get_width()//2, H-44))

    # minimap
    sc2=5; ox=W-MAP_W*sc2-8; oy=8
    bg=pygame.Surface((MAP_W*sc2+2,MAP_H*sc2+2),pygame.SRCALPHA)
    bg.fill((0,0,0,140)); screen.blit(bg,(ox-1,oy-1))
    for my in range(MAP_H):
        for mx in range(MAP_W):
            c=GAME_MAP[my][mx]
            if   c==0:    col2=(30,28,35)
            elif c in(8,9): col2=(30,180,60)
            else:         col2=(70,65,80)
            pygame.draw.rect(screen,col2,(ox+mx*sc2,oy+my*sc2,sc2-1,sc2-1))
    pygame.draw.circle(screen,C_GREEN,(ox+int(player.x*sc2),oy+int(player.y*sc2)),3)
    gcol=(C_RED if ghost.state==CHASE else C_ORANGE if ghost.state==INVESTIGATE else C_GHOST)
    pygame.draw.circle(screen,gcol,(ox+int(ghost.x*sc2),oy+int(ghost.y*sc2)),3)

# ── Screens ────────────────────────────────────────────────────────────────────
def flash(screen, col, alpha, ms):
    s=pygame.Surface((W,H)); s.fill(col); s.set_alpha(alpha)
    screen.blit(s,(0,0)); pygame.display.flip(); pygame.time.wait(ms)

def title_screen(screen, fb, fs):
    for y in range(H):
        sh=int(12*(1-y/H))
        pygame.draw.line(screen,(sh,sh//2,sh),(0,y),(W,y))
    t1=fb.render("HAUNTED HOUSE",True,(190,25,25))
    lines=[
        (fs,"Collect all items hidden in the house",     (170,170,170)),
        (fs,"Then reach the EXIT door to escape",        (150,150,150)),
        (fs,"──────────────────────────────────────────",(60,60,70)),
        (fs,"W / UP  =  Forward        S / DOWN  =  Back",(130,130,150)),
        (fs,"A / LEFT = Turn Left    D / RIGHT = Turn Right",(130,130,150)),
        (fs,"F = Toggle Torch          SPACE = Holy Cross",(130,130,150)),
        (fs,"──────────────────────────────────────────",(60,60,70)),
        (fs,"⚠  Grabbing an item triggers GHOST INVESTIGATION!",(210,130,30)),
        (fs,"   It will rush to that spot — don't get caught.",  (200,100,30)),
    ]
    screen.blit(t1,(W//2-t1.get_width()//2,55))
    for i,(fnt,msg,col) in enumerate(lines):
        s=fnt.render(msg,True,col)
        screen.blit(s,(W//2-s.get_width()//2,175+i*37))
    p=fs.render("Press  ENTER  to begin",True,C_WHITE)
    screen.blit(p,(W//2-p.get_width()//2,H-52))
    pygame.display.flip()

def over_screen(screen, fb, fs):
    screen.fill(C_BLACK)
    for _ in range(4):
        flash(screen,C_RED,160,70); pygame.time.wait(50)
    screen.fill((8,0,0))
    screen.blit(fb.render("GAME OVER",True,C_RED),              (W//2-fb.render("GAME OVER",True,C_RED).get_width()//2,H//2-90))
    screen.blit(fs.render("The ghost consumed your soul...",True,(180,50,50)), (W//2-200,H//2))
    screen.blit(fs.render("R – Retry      ESC – Quit",True,C_GREY),(W//2-130,H//2+65))
    pygame.display.flip()

def win_screen(screen, fb, fs):
    screen.fill((4,10,5))
    screen.blit(fb.render("YOU ESCAPED!",True,C_GREEN),(W//2-fb.render("YOU ESCAPED!",True,C_GREEN).get_width()//2,H//2-90))
    screen.blit(fs.render("You made it out of the haunted house.",True,(80,200,80)),(W//2-210,H//2))
    screen.blit(fs.render("R – Play again      ESC – Quit",True,C_GREY),(W//2-145,H//2+65))
    pygame.display.flip()

# ── Banner ─────────────────────────────────────────────────────────────────────
class Banner:
    def __init__(self): self.msg=""; self.t=0; self.col=C_WHITE
    def show(self,msg,dur=2.5,col=C_WHITE): self.msg=msg; self.t=dur; self.col=col
    def update(self,dt): self.t=max(0,self.t-dt)
    def draw(self,screen,font):
        if self.t<=0: return
        s=font.render(self.msg,True,self.col)
        bg=pygame.Surface((s.get_width()+22,s.get_height()+10),pygame.SRCALPHA)
        bg.fill((0,0,0,110))
        screen.blit(bg,(W//2-bg.get_width()//2,H//2+58))
        s.set_alpha(min(255,int(self.t*260)))
        screen.blit(s,(W//2-s.get_width()//2,H//2+63))

# ── Investigation alert ────────────────────────────────────────────────────────
class InvAlert:
    def __init__(self): self.t=0; self.dur=1
    def trigger(self,dur=6.0): self.t=dur; self.dur=dur
    def update(self,dt): self.t=max(0,self.t-dt)
    def draw(self,screen,font):
        if self.t<=0: return
        pulse=abs(math.sin(time.time()*5))
        a=int(110*pulse*(self.t/max(1,self.dur)))
        brd=pygame.Surface((W,H),pygame.SRCALPHA)
        for th in range(6):
            pygame.draw.rect(brd,(200,20,20,a),(th,th,W-th*2,H-th*2),2)
        screen.blit(brd,(0,0))
        msg=font.render("⚠  GHOST IS INVESTIGATING THIS AREA  ⚠",True,(220,60,60))
        msg.set_alpha(min(255,int(255*pulse)))
        screen.blit(msg,(W//2-msg.get_width()//2,10))

# ── Jump scares ────────────────────────────────────────────────────────────────
class JumpScares:
    def __init__(self):
        self.zones={(3,8),(10,3),(14,7),(6,12)}
        self.done=set(); self.active=False
    def check(self, player, ghost, snd, screen):
        if self.active: return
        cell=(int(player.x),int(player.y))
        if cell in self.zones and cell not in self.done:
            self.done.add(cell); self._fire(screen,snd,"zone")
        if ghost.dist(player.x,player.y)<1.0 and ghost.visible and ghost.state==CHASE:
            self._fire(screen,snd,"ghost")
    def _fire(self, screen, snd, kind):
        self.active=True; snd.play('jumpscare')
        flash(screen, C_WHITE if kind=="zone" else C_RED, 210, 130)
        self.active=False

# ── New game ───────────────────────────────────────────────────────────────────
def new_game():
    gmap=build_map()
    for r in range(MAP_H): GAME_MAP[r]=gmap[r]
    items=[{"pos": d["pos"], "name": d["name"], "col": d["col"], "collected": False}
           for d in ITEM_DEFS]
    return Player(), Ghost(), items, False, 0.0

# ── Main ───────────────────────────────────────────────────────────────────────
def main():
    pygame.init()
    screen=pygame.display.set_mode((W,H))
    pygame.display.set_caption("HAUNTED HOUSE")
    clock=pygame.time.Clock()
    fb=pygame.font.SysFont("couriernew",52,bold=True)
    fs=pygame.font.SysFont("couriernew",21)
    snd=SoundManager()

    title_screen(screen,fb,fs)
    while True:
        ev=pygame.event.wait()
        if ev.type==pygame.QUIT: pygame.quit(); sys.exit()
        if ev.type==pygame.KEYDOWN:
            if ev.key==pygame.K_ESCAPE: pygame.quit(); sys.exit()
            if ev.key==pygame.K_RETURN: break

    player,ghost,items,door_open,difficulty=new_game()
    banner=Banner(); inv_alert=InvAlert(); scares=JumpScares()
    state="play"; amb_t=0.0; heart_t=0.0

    while True:
        dt=min(clock.tick(FPS)/1000.0, 0.05)

        # ── Events ────────────────────────────────────────────────────────
        for ev in pygame.event.get():
            if ev.type==pygame.QUIT: pygame.quit(); sys.exit()
            if ev.type!=pygame.KEYDOWN: continue
            if ev.key==pygame.K_ESCAPE: pygame.quit(); sys.exit()
            if state in("over","win"):
                if ev.key==pygame.K_r:
                    player,ghost,items,door_open,difficulty=new_game()
                    banner=Banner(); inv_alert=InvAlert(); scares=JumpScares(); state="play"
                continue
            if ev.key==pygame.K_f:
                player.torch_on=not player.torch_on; snd.play('torch')
            if ev.key==pygame.K_SPACE:
                if player.cross_cd<=0 and not player.cross_on:
                    player.cross_on=True; player.cross_t=2.5; player.cross_cd=9.0
                    snd.play('cross')
                    if ghost.dist(player.x,player.y)<5:
                        ghost.repel()
                        banner.show("✝  Ghost Repelled!",3.0,(200,200,255))
                    else:
                        banner.show("✝  Holy Cross Raised!",2.0,(200,200,255))

        if state!="play":
            (over_screen if state=="over" else win_screen)(screen,fb,fs)
            clock.tick(15); continue

        # ── Update ────────────────────────────────────────────────────────
        keys=pygame.key.get_pressed()
        player.update(keys,dt,snd)
        ghost.update(player,dt,snd,difficulty)
        banner.update(dt); inv_alert.update(dt)

        d_ghost=ghost.dist(player.x,player.y)
        if d_ghost<5:
            heart_t-=dt
            if heart_t<=0:
                snd.play('heartbeat'); heart_t=max(0.3,d_ghost*0.18)

        # ── Item pickup ───────────────────────────────────────────────────
        for item in items:
            if item["collected"]: continue
            if math.hypot(item["pos"][0]-player.x, item["pos"][1]-player.y)<0.75:
                item["collected"]=True
                snd.play('item')
                ghost.investigate(item["pos"][0], item["pos"][1])
                snd.play('alert')
                inv_alert.trigger(8.0)
                banner.show(f"Grabbed  {item['name']}!  — FLEE NOW!", 3.5, C_YELLOW)
                n_col=sum(1 for it in items if it["collected"])
                difficulty=n_col/TOTAL_ITEMS
                if n_col==TOTAL_ITEMS:
                    door_open=True
                    GAME_MAP[EXIT_ROW][EXIT_COL]=9
                    banner.show("ALL ITEMS — Reach the EXIT door!",5.0,C_EXIT)
                    snd.play('win')

        # ── Exit check ────────────────────────────────────────────────────
        if door_open and int(player.x)==EXIT_COL and int(player.y)==EXIT_ROW:
            state="win"; continue

        # ── Ghost catches player ───────────────────────────────────────────
        if d_ghost<0.75 and not player.cross_on:
            snd.play('lose'); state="over"; continue

        scares.check(player,ghost,snd,screen)

        amb_t-=dt
        if amb_t<=0:
            if d_ghost<8: snd.play('ghost')
            amb_t=random.uniform(6,13)/(1+difficulty*0.4)

        # ── Draw ──────────────────────────────────────────────────────────
        zbuf=cast_scene(player,screen)

        for item in items:
            if not item["collected"]:
                bob=0.08*math.sin(time.time()*2.5)
                draw_sprite(screen,player,item["pos"][0],item["pos"][1]+bob,
                            item["col"],zbuf,scale=0.28)

        if ghost.visible and ghost.state!=FLEE:
            ga=max(30,min(225,int(225-d_ghost*22)))
            draw_sprite(screen,player,ghost.x,ghost.y,C_GHOST,zbuf,scale=0.65,alpha=ga)

        ghost_near=max(0.0,(4-d_ghost)/4) if d_ghost<4 else 0.0
        draw_lighting(screen,player,ghost_near)

        if player.cross_on:
            g2=pygame.Surface((W,H),pygame.SRCALPHA)
            pa=int(35+20*math.sin(time.time()*9))
            pygame.draw.circle(g2,(140,140,255,pa),(W//2,H//2),170)
            screen.blit(g2,(0,0))
            cx=fb.render("✝",True,(210,210,255)); cx.set_alpha(210)
            screen.blit(cx,(W//2-cx.get_width()//2,H-145))

        # crosshair
        pygame.draw.circle(screen,(180,180,180),(W//2,H//2),3,1)

        inv_alert.draw(screen,fs)
        draw_hud(screen,fs,player,items,door_open,ghost)
        banner.draw(screen,fs)
        pygame.display.flip()

if __name__=="__main__":
    main()