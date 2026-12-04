"""
╔══════════════════════════════════════════════════════════════════╗
║         MANSION OF LOST MEMORY  v2.0 — FINAL                     ║
║   Minimap always on + Full map on M + Slower movement           ║
║   + THE SCISSORS CREATURE  (8-dir 3D-rendered sprite)           ║
╚══════════════════════════════════════════════════════════════════╝
"""

import pygame, math, random, json, os, sys, time, array, collections

# ========== SCISSORS CREATURE SPRITE LOADER ==========
# Loads the 8 pre-rendered directional PNGs from assets/sprites/.
# Falls back to procedurally generated art if any file is missing.
_SCISSORS_FRAMES = None        # list of 8 pygame.Surface once loaded
_SCISSORS_LOAD_ATTEMPTED = False  # avoid re-attempting after first failure

def _load_scissors_frames():
    """Load the 8 directional PNGs.  Must be called AFTER pygame.display.set_mode()
    so that convert_alpha() works.  Caches on success; retries are skipped after
    the first successful load or after a confirmed missing-file failure."""
    global _SCISSORS_FRAMES, _SCISSORS_LOAD_ATTEMPTED
    if _SCISSORS_FRAMES is not None:
        return _SCISSORS_FRAMES
    if _SCISSORS_LOAD_ATTEMPTED:
        return None   # already tried and failed — use fallback

    # Only attempt once pygame display is initialised
    if not pygame.display.get_init():
        return None

    _SCISSORS_LOAD_ATTEMPTED = True
    frames = []
    # Look in assets/sprites/ next to the script file
    script_dir = os.path.dirname(os.path.abspath(__file__))
    sprite_dir = os.path.join(script_dir, "assets", "sprites")
    for i in range(8):
        path = os.path.join(sprite_dir, f"scissors_{i}.png")
        if not os.path.exists(path):
            print(f"[scissors] Missing sprite: {path}")
            print(f"[scissors] Make sure assets/sprites/scissors_0..7.png are next to {os.path.basename(__file__)}")
            return None
        try:
            surf = pygame.image.load(path).convert_alpha()
            frames.append(surf)
        except Exception as e:
            print(f"[scissors] Failed to load {path}: {e}")
            return None

    _SCISSORS_FRAMES = frames
    print(f"[scissors] Loaded 8 directional sprites OK from {sprite_dir}")
    return _SCISSORS_FRAMES


def get_scissors_surf(entity_angle, player_x, player_y, entity_x, entity_y):
    """Return the correct directional frame for the scissors creature.

    The frame is chosen by the angle FROM the player TO the creature
    relative to the creature's own facing, giving Doom-style 8-dir rotation.
    """
    frames = _load_scissors_frames()
    if frames is None:
        # Fallback: return None so gen_entity_sprite() is used instead
        return None
    # Vector from entity to player
    dx = player_x - entity_x
    dy = player_y - entity_y
    view_angle = math.atan2(dy, dx)          # world angle player is at
    # Difference from entity's own facing
    diff = (view_angle - entity_angle) % (math.pi * 2)
    # Map to one of 8 sectors (sector 0 = player facing the front of entity)
    sector = int((diff + math.pi / 8) / (math.pi / 4)) % 8
    return frames[sector]

# ========== CONSTANTS ==========
WIDTH, HEIGHT  = 1280, 720
HALF_H         = HEIGHT // 2
FOV            = math.pi / 3
HALF_FOV       = FOV / 2
NUM_RAYS       = 240
MAX_DEPTH      = 25
DELTA_ANGLE    = FOV / NUM_RAYS
DIST           = NUM_RAYS / (2 * math.tan(HALF_FOV))
SCALE          = WIDTH // NUM_RAYS
MOVE_SPEED     = 0.035        # reduced for better pacing
ROT_SPEED      = 0.035
SPRINT_MULT    = 1.6
CROUCH_MULT    = 0.5
FPS_TARGET     = 60
SAVE_FILE      = "mansion_save.json"

# Tile types
AIR, WALL, DOOR, WINDOW, MIRROR, BOOKCASE, PAINTING, STAIR, LOCKED_DOOR = range(9)

# Colours
C_BLACK=(0,0,0); C_DARK=(8,8,12); C_FLOOR=(20,15,10); C_CEIL=(45,28,14)
C_RED=(180,20,20); C_DRED=(100,10,10); C_BLOOD=(130,0,0); C_WHITE=(240,240,240)
C_GREY=(80,80,90); C_DGREY=(30,30,38); C_BONE=(200,190,170); C_AMBER=(200,140,40)
C_GREEN=(20,140,60); C_PURPLE=(80,20,120); C_TEAL=(20,100,110); C_SEPIA=(160,120,70)
C_GOLD=(220,180,60)

WALL_COLORS = {
    WALL:        [(48,40,32),(42,35,28),(55,46,37),(36,30,23)],
    DOOR:        [(100,62,28),(115,75,32),(88,54,22),(108,68,30)],
    LOCKED_DOOR: [(140,30,30),(120,25,25),(160,40,40),(110,20,20)],
    WINDOW:      [(55,80,130),(40,65,110),(65,95,150),(45,72,120)],
    MIRROR:      [(170,195,220),(155,178,205),(185,208,232),(160,185,212)],
    BOOKCASE:    [(72,44,18),(85,52,20),(60,36,14),(78,48,19)],
    PAINTING:    [(180,100,50),(165,88,42),(195,112,58),(172,94,46)],
    STAIR:       [(140,110,50),(120,95,42),(160,125,58),(130,100,46)],
}

# ========== SOUND SYSTEM ==========
class SoundBank:
    SAMPLE_RATE = 22050
    def __init__(self):
        self.enabled = False
        self.sounds = {}
        try:
            pygame.mixer.pre_init(self.SAMPLE_RATE, -16, 2, 512)
            pygame.mixer.init()
            pygame.mixer.set_num_channels(16)
            self.enabled = True
            self._build_all()
        except Exception as e:
            print(f"Audio disabled: {e}")

    def _make(self, samples):
        if not self.enabled: return None
        n = len(samples)
        buf = array.array('h')
        for s in samples:
            v = max(-1.0, min(1.0, s))
            i = int(v * 32000)
            buf.append(i); buf.append(i)
        try:
            return pygame.mixer.Sound(buffer=buf.tobytes())
        except Exception:
            return None

    def _tone(self, freq, dur, amp=0.3, decay=True, noise=0.0, vibrato=0.0):
        sr = self.SAMPLE_RATE
        n = int(sr * dur)
        out = []
        for i in range(n):
            t = i / sr
            env = 1.0 if not decay else max(0.0, 1.0 - t/dur)
            vib = math.sin(t * 2*math.pi * 4) * vibrato
            v = math.sin(2*math.pi*(freq+vib)*t) * amp * env
            if noise:
                v += (random.random()*2-1) * noise * env
            out.append(v)
        return out

    def _noise_burst(self, dur, amp=0.4, lp=0.5):
        sr = self.SAMPLE_RATE
        n = int(sr * dur)
        out = []; prev = 0.0
        for i in range(n):
            t = i / sr
            env = max(0.0, 1.0 - t/dur)
            raw = (random.random()*2-1)
            prev = prev*lp + raw*(1-lp)
            out.append(prev * amp * env)
        return out

    def _build_all(self):
        self.sounds['step'] = self._make(self._tone(110, 0.08, 0.25, True, 0.4))
        self.sounds['step_run'] = self._make(self._tone(140, 0.06, 0.35, True, 0.5))
        creak = []
        for i in range(15000):
            t = i/22050
            f = 80 + math.sin(t*3) * 30
            v = math.sin(2*math.pi*f*t) * 0.3 * (1 - t/0.7)
            v += (random.random()*2-1)*0.15 * (1 - t/0.7)
            creak.append(v)
        self.sounds['door'] = self._make(creak)
        clack = self._tone(220, 0.1, 0.5, True, 0.3) + self._tone(180, 0.08, 0.4, True, 0.2)
        self.sounds['locked'] = self._make(clack)
        pk = self._tone(880, 0.15, 0.3)
        for i in range(len(pk)):
            pk[i] += math.sin(2*math.pi*1320*(i/22050)) * 0.2 * max(0, 1 - i/len(pk))
        self.sounds['pickup'] = self._make(pk)
        self.sounds['note'] = self._make(self._noise_burst(0.4, 0.25, 0.7))
        self.sounds['click'] = self._make(self._tone(1200, 0.04, 0.4, True, 0.0))
        beat = self._tone(55, 0.15, 0.5, True, 0.0) + [0]*3000 + self._tone(50, 0.18, 0.4, True, 0.0)
        self.sounds['heart'] = self._make(beat)
        self.sounds['whisper'] = self._make(self._noise_burst(1.2, 0.18, 0.85))
        gr = []
        for i in range(int(22050*1.5)):
            t = i/22050
            v = math.sin(2*math.pi*60*t) * 0.4
            v += math.sin(2*math.pi*90*t) * 0.2
            v += (random.random()*2-1)*0.3
            v *= max(0, 1 - t/1.5)
            gr.append(v)
        self.sounds['growl'] = self._make(gr)
        sc = []
        for i in range(int(22050*0.8)):
            t = i/22050
            f = 600 + math.sin(t*8)*150
            v = math.sin(2*math.pi*f*t) * 0.5
            v += (random.random()*2-1)*0.3
            v *= max(0, 1 - t/0.8) * (t/0.05 if t<0.05 else 1)
            sc.append(v)
        self.sounds['scream'] = self._make(sc)
        self.sounds['chime'] = self._make(self._tone(440, 1.5, 0.3, True) + self._tone(330, 1.0, 0.25, True))
        dr = []
        for i in range(int(22050*4)):
            t = i/22050
            v = math.sin(2*math.pi*45*t)*0.15
            v += math.sin(2*math.pi*67*t)*0.08
            v += math.sin(2*math.pi*30*t + math.sin(t*0.3))*0.10
            v += (random.random()*2-1)*0.04
            dr.append(v)
        self.sounds['ambience'] = self._make(dr)
        ps = self._tone(523,0.18,0.3)+self._tone(659,0.18,0.3)+self._tone(784,0.3,0.3)
        self.sounds['solve'] = self._make(ps)
        hb = []
        for i in range(int(22050*1.0)):
            t = i/22050
            env = 0
            if t < 0.08: env = t/0.08
            elif t < 0.18: env = 1 - (t-0.08)/0.10
            elif 0.30 < t < 0.38: env = (t-0.30)/0.08
            elif 0.38 < t < 0.50: env = 1 - (t-0.38)/0.12
            v = math.sin(2*math.pi*55*t) * env * 0.6
            hb.append(v)
        self.sounds['heartbeat'] = self._make(hb)
        self.sounds['ui'] = self._make(self._tone(800, 0.05, 0.25))
        # Jumpscare stinger — sudden loud high-low crash
        js = []
        for i in range(int(22050*0.3)):
            t=i/22050
            f=800-t*2000
            v=math.sin(2*math.pi*max(50,f)*t)*0.6*(1-t/0.3)
            v+=(random.random()*2-1)*0.4*(1-t/0.3)
            js.append(v)
        self.sounds['jumpscare'] = self._make(js)
        # Stomp for brute
        stomp=[]
        for i in range(int(22050*0.2)):
            t=i/22050
            v=math.sin(2*math.pi*40*t)*0.8*(1-t/0.2)
            v+=(random.random()*2-1)*0.5*(1-t/0.2)
            stomp.append(v)
        self.sounds['stomp'] = self._make(stomp)
        # Crawler skitter
        skit=[]
        for i in range(int(22050*0.15)):
            t=i/22050
            f=400+math.sin(t*50)*200
            v=math.sin(2*math.pi*f*t)*0.3*(1-t/0.15)
            v+=(random.random()*2-1)*0.2
            skit.append(v)
        self.sounds['skitter'] = self._make(skit)
        lt = []
        for i in range(int(22050*1.2)):
            t = i/22050
            f = 200 + t*400
            v = math.sin(2*math.pi*f*t) * 0.3 * max(0, 1 - t/1.2)
            lt.append(v)
        self.sounds['transition'] = self._make(lt)

    def play(self, name, vol=1.0, loop=0):
        if not self.enabled: return None
        s = self.sounds.get(name)
        if not s: return None
        try:
            s.set_volume(max(0.0, min(1.0, vol)))
            return s.play(loops=loop)
        except Exception:
            return None

    def stop_all(self):
        if self.enabled: pygame.mixer.stop()

SFX = None

# ========== MAPS (unchanged) ==========
MAP_GROUND = """
########################################
#W....#......#B....B#......#......#W..#
#.....#......#......#......#......#...#
#..@..D......#..P...#..M...D......D...#
#.....#......#......#......#......#...#
#.....#####D######D########.......#...#
#.....#..............#......#######...#
#######..............#......#.........#
#......c.............D......D...k.....#
#......##############.......#.........#
#......#............#######D###########
#......#............#.................#
#......D............D.......q.........#
#......#............#.................#
###D###############D#.........S........#
#......#............#.................#
#W.....D.......B....#.......X.........#
#......#............###################
########################################
"""

MAP_SECOND = """
########################################
#W..#......#......#W.#......#......#..#
#...#......#......#..#......#......#..#
#...D..M...D..P...#..D......D......D..#
#...#......#......#..#......#......#..#
#####D######D########.......##########
#......#......#......#......#......#..#
#...c..#......D......D...q..D......#..#
#......#......#......#......#......#..#
#......######D############D########...#
#......#............................S.#
#...@..D.......k....................T.#
#......#..............................#
#############D###########D#############
#......#......#......#......#......#W.#
#......D......D......D......D......D..#
#......#......#......#......#......#..#
#......#......#......#......#......#..#
########################################
"""

MAP_THIRD = """
###############################
#W....#.......#.......#.....W#
#.....#.......#.......#......#
#..@..D...M...D...P...D..k...#
#.....#.......#.......#......#
#####D########D#######D#######
#............................#
#.......c....................#
#............................#
###D###D#########D#D###D######
#......#...........#.........#
#......#......q....#....X....#
#...s..#...........#.........#
#......#...........#.........#
###############################
"""

MAP_OUTSIDE = """
##########################################
#........................................#
#........................................#
#........................................#
#.................GATE...................#
#............(escape).....................#
#........................................#
#............@...........................# 
#.................X......................#
#........................................#
##########################################
"""

ZONE_RAW = {
    'ground': MAP_GROUND, 'second': MAP_SECOND,
    'third':  MAP_THIRD,  'outside': MAP_OUTSIDE,
}
ZONE_NAMES = {
    'ground':  'Ground Floor',
    'second':  'Second Floor',
    'third':   'Attic',
    'outside': 'Garden — Escape',
}

def parse_map(raw):
    legend = {'#':WALL,'D':DOOR,'L':LOCKED_DOOR,'W':WINDOW,'M':MIRROR,
              'B':BOOKCASE,'P':PAINTING,'.':AIR,'@':AIR,' ':AIR}
    portals = {'S':AIR,'s':AIR,'T':AIR,'X':AIR,'c':AIR,'k':AIR,'q':AIR}
    legend.update(portals)
    grid=[]
    start=(2.5,2.5)
    markers={}
    rows = [r for r in raw.strip('\n').split('\n')]
    maxw = max(len(r) for r in rows)
    for ry, row in enumerate(rows):
        if len(row) < maxw: row = row + '.'*(maxw-len(row))
        line=[]
        for cx, ch in enumerate(row):
            if ch=='@': start=(cx+0.5, ry+0.5)
            if ch in 'SsTXckq':
                markers[(cx,ry)] = ch
                line.append(AIR)
            else:
                line.append(legend.get(ch, AIR))
        grid.append(line)
    return grid, start, markers

# ========== TEXTURE GENERATORS ==========
def gen_wall_tex(base, size=64):
    s = pygame.Surface((size,size)); rng = random.Random(base[0]*1000+base[1]*100+base[2])
    s.fill(base)
    for _ in range(size*2):
        x=rng.randint(0,size-4); y=rng.randint(0,size-4)
        w=rng.randint(1,5); h=rng.randint(1,4); v=rng.randint(-18,18)
        c=tuple(max(0,min(255,base[i]+v)) for i in range(3))
        pygame.draw.rect(s,c,(x,y,w,h))
    for _ in range(size//6):
        ly=rng.randint(0,size-1)
        pygame.draw.line(s,tuple(max(0,base[i]-25) for i in range(3)),(0,ly),(size-1,ly))
    return s

def gen_door_tex(base, size=64):
    s = pygame.Surface((size,size)); s.fill(base)
    rng = random.Random(base[0]*777)
    pw = size//4
    for p in range(4):
        px = p*pw
        v = rng.randint(-12,12)
        c = tuple(max(0,min(255,base[i]+v)) for i in range(3))
        pygame.draw.rect(s,c,(px+1,1,pw-2,size-2))
    dark = tuple(max(0,base[i]-30) for i in range(3))
    for p in range(1,4):
        pygame.draw.line(s,dark,(p*pw,0),(p*pw,size-1),2)
    pygame.draw.line(s,dark,(0,size//2),(size-1,size//2),2)
    pygame.draw.circle(s,(200,160,60),(size-10,size//2),3)
    pygame.draw.rect(s,dark,(0,0,size,size),2)
    return s

def gen_locked_door_tex(base, size=64):
    s = gen_door_tex(base, size)
    pygame.draw.rect(s,(80,10,10),(size//2-8,size//2-12,16,24))
    pygame.draw.rect(s,(180,30,30),(size//2-6,size//2-10,12,20))
    pygame.draw.circle(s,(20,5,5),(size//2,size//2-2),3)
    pygame.draw.rect(s,(20,5,5),(size//2-1,size//2,2,6))
    return s

def gen_bookcase_tex(base, size=64):
    s = pygame.Surface((size,size))
    dw = tuple(max(0,base[i]-25) for i in range(3))
    s.fill(dw); rng = random.Random(base[0]*999)
    SP=[(180,30,30),(30,100,180),(180,140,30),(80,160,80),(160,60,160),(30,140,140)]
    sh = size//4; st = 3
    for sf in range(4):
        sy = sf*sh
        pygame.draw.rect(s,base,(0,sy+sh-st,size,st))
        x=1
        while x<size-2:
            bw=rng.randint(4,10); bh=rng.randint(sh-st-10,sh-st-2); bh=max(4,bh)
            bc=rng.choice(SP); bc=tuple(max(0,min(255,bc[i]+rng.randint(-20,20))) for i in range(3))
            by=sy+(sh-st-bh)
            pygame.draw.rect(s,bc,(x,by,min(bw,size-x-1),bh))
            x += bw + rng.randint(0,2)
    pygame.draw.rect(s,dw,(0,0,2,size)); pygame.draw.rect(s,dw,(size-2,0,2,size))
    return s

def gen_mirror_tex(base, size=64):
    s = pygame.Surface((size,size))
    for y in range(size):
        t=y/size; r=int(140+60*t); g=int(155+50*t); b=int(175+55*t)
        pygame.draw.line(s,(r,g,b),(0,y),(size-1,y))
    rng = random.Random(42)
    for _ in range(8):
        sx=rng.randint(0,size)
        pygame.draw.line(s,(230,240,255),(sx,0),(sx+rng.randint(-8,8),size-1),1)
    g = pygame.Surface((size//3,size//2),pygame.SRCALPHA); g.fill((20,20,30,80))
    s.blit(g,(size//3,size//4))
    pygame.draw.rect(s,(180,140,40),(0,0,size,size),4)
    pygame.draw.rect(s,(140,100,20),(1,1,size-2,size-2),1)
    return s

def gen_painting_tex(base, size=64):
    s = pygame.Surface((size,size)); s.fill((210,195,165))
    rng = random.Random(base[0]*333+base[2])
    style=rng.randint(0,2)
    if style==0:
        for y in range(size-12):
            t=y/(size-12)
            pygame.draw.line(s,(int(30+60*t),int(20+40*t),int(40+50*t)),(2,2+y),(size-3,2+y))
        pygame.draw.rect(s,(18,14,10),(2,size-18,size-4,16))
        pygame.draw.line(s,(8,6,4),(size//2,size-18),(size//2,size//3),3)
        pygame.draw.rect(s,(160,20,20),(size//2-4,size//2-6,8,10))
    elif style==1:
        pygame.draw.rect(s,(15,10,20),(2,2,size-4,size-4))
        pygame.draw.ellipse(s,(220,195,175),(size//2-10,size//4,20,26))
        pygame.draw.ellipse(s,(0,0,0),(size//2-7,size//4+7,5,7))
        pygame.draw.ellipse(s,(0,0,0),(size//2+2,size//4+7,5,7))
    else:
        cs=[(80,20,20),(120,60,10),(40,20,60),(20,40,60),(60,10,10)]
        bh=(size-4)//len(cs)
        for bi,bc in enumerate(cs):
            pygame.draw.rect(s,bc,(2,2+bi*bh,size-4,bh))
    pygame.draw.rect(s,(160,120,30),(0,0,size,size),4)
    pygame.draw.rect(s,(120,85,15),(1,1,size-2,size-2),1)
    return s

def gen_window_tex(base, size=64):
    s = pygame.Surface((size,size))
    rng = random.Random(base[1]*555)
    for y in range(size):
        t=y/size
        pygame.draw.line(s,(int(10+15*t),int(15+20*t),int(25+35*t)),(0,y),(size-1,y))
    gx=rng.randint(10,size-10); gy=rng.randint(10,size//2)
    for gr in range(10,0,-1):
        ga=30-gr*2
        gs=pygame.Surface((gr*2,gr*2),pygame.SRCALPHA)
        pygame.draw.ellipse(gs,(200,80+rng.randint(0,40),10,ga),(0,0,gr*2,gr*2))
        s.blit(gs,(gx-gr,gy-gr))
    pygame.draw.rect(s,(55,50,45),(0,0,size,size),4)
    pygame.draw.line(s,(55,50,45),(size//2-1,4),(size//2-1,size-5),3)
    pygame.draw.line(s,(55,50,45),(4,size//2-1),(size-5,size//2-1),3)
    return s

def gen_stair_tex(base, size=64):
    s = pygame.Surface((size,size)); s.fill(base)
    sh = size//6
    for st in range(6):
        y=st*sh; sd=max(0,min(255,base[0]+(st-3)*15))
        c=(sd,max(0,sd-4),max(0,sd-8))
        pygame.draw.rect(s,c,(0,y,size,sh))
        pygame.draw.line(s,(min(255,c[0]+30),)*3,(0,y),(size-1,y),2)
    cx=size//2
    pygame.draw.polygon(s,(220,180,40),
        [(cx,4),(cx-9,16),(cx-4,16),(cx-4,28),(cx+4,28),(cx+4,16),(cx+9,16)])
    return s

# ========== FURNITURE TEXTURES ==========
def _fs(w,h): return pygame.Surface((w,h), pygame.SRCALPHA)

def furn_chair(seed=0):
    s=_fs(48,96); rng=random.Random(seed+1)
    wood=(110,70,30); dark=(70,42,16); light=(145,95,45)
    for lx in (8,36):
        for y in range(72,96):
            v=rng.randint(-8,8); c=tuple(max(0,min(255,wood[i]+v)) for i in range(3))+(255,)
            pygame.draw.line(s,c,(lx,y),(lx+3,y))
    for y in range(48,64):
        c=tuple(max(0,min(255,light[i]+rng.randint(-6,6))) for i in range(3))+(255,)
        pygame.draw.rect(s,c,(4,y,40,1))
    pygame.draw.rect(s,dark+(200,),(4,64,40,3))
    for sx in range(10,40,12):
        for y in range(12,46):
            c=tuple(max(0,min(255,wood[i]+rng.randint(-10,10))) for i in range(3))+(255,)
            pygame.draw.line(s,c,(sx,y),(sx+7,y))
    pygame.draw.rect(s,dark+(255,),(2,12,44,5))
    return s

def furn_table(seed=0):
    s=_fs(96,96); rng=random.Random(seed+2)
    wood=(95,58,22); light=(130,85,38); dark=(55,30,10)
    for y in range(0,32):
        c=tuple(max(0,min(255,(light if y<4 else wood)[i]+rng.randint(-8,8))) for i in range(3))+(255,)
        pygame.draw.rect(s,c,(0,y,96,1))
    pygame.draw.rect(s,dark+(230,),(0,32,96,6))
    for lx in (6,82):
        for y in range(38,96):
            c=tuple(max(0,min(255,wood[i]+rng.randint(-6,6))) for i in range(3))+(255,)
            pygame.draw.rect(s,c,(lx,y,8,1))
    pygame.draw.rect(s,dark+(180,),(8,80,80,4))
    return s

def furn_bed(seed=0):
    s=_fs(96,128); rng=random.Random(seed+3)
    wood=(90,58,24); light=(120,80,34); dark=(50,28,10)
    mat=(180,165,145); blanket=(55,38,28); pillow=(220,210,195)
    for y in range(0,28):
        c=tuple(max(0,min(255,light[i]+rng.randint(-6,6))) for i in range(3))+(255,)
        pygame.draw.rect(s,c,(0,y,96,1))
    for y in range(110,128):
        c=tuple(max(0,min(255,wood[i]+rng.randint(-6,6))) for i in range(3))+(255,)
        pygame.draw.rect(s,c,(0,y,96,1))
    for y in range(28,110):
        c=tuple(max(0,min(255,mat[i]+rng.randint(-5,5))) for i in range(3))+(255,)
        pygame.draw.rect(s,c,(4,y,88,1))
    bs=28+int(82*0.45)
    for y in range(bs,110):
        c=tuple(max(0,min(255,blanket[i]+rng.randint(-4,4))) for i in range(3))+(255,)
        pygame.draw.rect(s,c,(4,y,88,1))
    for px in (10,52):
        pygame.draw.rect(s,pillow+(240,),(px,32,30,18))
        pygame.draw.rect(s,dark+(120,),(px,32,30,18),1)
    return s

def furn_dresser(seed=0):
    s=_fs(80,128); rng=random.Random(seed+4)
    wood=(100,65,28); dark=(55,32,12); metal=(165,155,130)
    for y in range(40,128):
        c=tuple(max(0,min(255,wood[i]+rng.randint(-6,6))) for i in range(3))+(255,)
        pygame.draw.rect(s,c,(0,y,80,1))
    dh=(128-40-8)//3
    for d in range(3):
        dy=40+d*dh+4
        pygame.draw.rect(s,dark+(255,),(4,dy,72,dh-2))
        pygame.draw.rect(s,metal+(255,),(30,dy+dh//2-3,20,6))
    silver=(190,200,215)
    for y in range(0,38):
        c=(int(silver[0]*0.9),int(silver[1]*0.9),silver[2],220)
        pygame.draw.rect(s,c,(20,y,40,1))
    pygame.draw.rect(s,(140,110,50,255),(20,0,40,38),3)
    pygame.draw.rect(s,dark+(255,),(0,38,80,3))
    return s

def furn_armchair(seed=0):
    s=_fs(72,112); rng=random.Random(seed+5)
    fab=(80,35,20); light=(110,55,32); shadow=(45,18,8); trim=(60,40,18)
    for y in range(56,80):
        c=tuple(max(0,min(255,fab[i]+rng.randint(-5,5))) for i in range(3))+(255,)
        pygame.draw.rect(s,c,(8,y,56,1))
    for ax in (0,64):
        for y in range(46,80):
            c=tuple(max(0,min(255,light[i]+rng.randint(-4,4))) for i in range(3))+(255,)
            pygame.draw.rect(s,c,(ax,y,8,1))
    for y in range(14,56):
        c=tuple(max(0,min(255,light[i]+rng.randint(-5,5))) for i in range(3))+(255,)
        pygame.draw.rect(s,c,(8,y,56,1))
    for lx in (10,60):
        for y in range(80,112):
            c=tuple(max(0,min(255,trim[i]+rng.randint(-6,6))) for i in range(3))+(255,)
            pygame.draw.line(s,c,(lx,y),(lx+6,y))
    pygame.draw.rect(s,trim+(255,),(4,10,64,5))
    return s

def furn_candelabra(seed=0):
    s=_fs(28,112); rng=random.Random(seed+6)
    iron=(40,38,36); flame=(230,140,20); wax=(220,210,195)
    for cx in (7,14,21):
        for fy in range(0,10):
            t=fy/10; fw=max(1,int(4*(1-t)))
            fc=(int(flame[0]*(1-t)+230*t),int(flame[1]*(1-t)+80*t),int(20*(1-t)),int(220*(1-t*0.5)))
            pygame.draw.rect(s,fc,(cx-fw//2,fy,fw,1))
        for wy in range(10,26):
            c=tuple(max(0,min(255,wax[i]+rng.randint(-4,4))) for i in range(3))+(255,)
            pygame.draw.rect(s,c,(cx-2,wy,4,1))
    pygame.draw.rect(s,iron+(255,),(2,26,24,3))
    for y in range(26,104):
        c=tuple(max(0,min(60,iron[i]+rng.randint(-3,3))) for i in range(3))+(255,)
        pygame.draw.rect(s,c,(12,y,4,1))
    pygame.draw.rect(s,iron+(255,),(4,104,20,8))
    return s

def furn_clock(seed=0):
    s=_fs(48,128); rng=random.Random(seed+7)
    oak=(60,38,16); light=(85,55,24); dark=(35,20,8)
    s.fill(oak+(240,))
    pygame.draw.rect(s,light+(255,),(0,0,48,18))
    pygame.draw.ellipse(s,light+(255,),(4,0,40,30))
    pygame.draw.rect(s,dark+(255,),(0,18,48,3))
    fr=20
    pygame.draw.circle(s,(220,210,180,255),(24,46),fr)
    pygame.draw.circle(s,dark+(255,),(24,46),fr,2)
    pygame.draw.line(s,dark+(255,),(24,46),(24,32),2)
    pygame.draw.line(s,dark+(200,),(24,46),(38,46),1)
    pygame.draw.rect(s,(140,165,185,80),(6,72,36,46))
    pygame.draw.rect(s,dark+(255,),(6,72,36,46),1)
    pygame.draw.line(s,dark+(180,),(24,76),(24,96),1)
    pygame.draw.circle(s,(140,110,40,220),(24,98),6)
    pygame.draw.rect(s,dark+(255,),(0,118,48,10))
    return s

def furn_fireplace(seed=0):
    s=_fs(96,80); rng=random.Random(seed+8)
    stone=(85,75,65); mortar=(55,48,42)
    for y in range(80):
        for x in range(96):
            v=rng.randint(-10,10) if (x*7+y*13)%100<80 else -30
            c=tuple(max(0,min(255,stone[i]+v)) for i in range(3))+(255,)
            s.set_at((x,y),c)
    for by in range(0,80,12):
        pygame.draw.line(s,mortar+(200,),(0,by),(95,by))
    pygame.draw.rect(s,(8,5,2,255),(16,20,64,60))
    pygame.draw.ellipse(s,(8,5,2,255),(16,4,64,32))
    fc=[(230,120,10),(220,80,5),(240,200,50)]
    for fy in range(40,80):
        t=1.0-(fy-40)/40; fw=int(40*t)
        col=rng.choice(fc); a=int(200*t)
        pygame.draw.rect(s,col+(a,),(48-fw//2+rng.randint(-3,3),fy,fw,1))
    pygame.draw.rect(s,(70,55,35,255),(0,14,96,8))
    return s

def furn_desk(seed=0):
    s=_fs(80,96); rng=random.Random(seed+9)
    wood=(80,52,20); dark=(45,26,8); paper=(230,220,195)
    for y in range(0,18):
        c=tuple(max(0,min(255,wood[i]+rng.randint(-6,6))) for i in range(3))+(255,)
        pygame.draw.rect(s,c,(0,y,80,1))
    pygame.draw.rect(s,paper+(230,),(8,4,28,12))
    pygame.draw.rect(s,dark+(80,),(8,4,28,12),1)
    pygame.draw.rect(s,(180,155,60,255),(58,0,4,12))
    pygame.draw.ellipse(s,(180,155,60,255),(50,0,16,6))
    pygame.draw.circle(s,(255,240,180,200),(58,3),3)
    pygame.draw.rect(s,dark+(255,),(0,18,80,5))
    for lx in (5,67):
        for y in range(23,96):
            c=tuple(max(0,min(255,wood[i]+rng.randint(-5,5))) for i in range(3))+(255,)
            pygame.draw.rect(s,c,(lx,y,8,1))
    return s

def furn_wardrobe(seed=0):
    s=_fs(72,128); rng=random.Random(seed+10)
    wood=(65,40,16); dark=(38,22,8); light=(90,58,24); metal=(155,145,120)
    s.fill(dark+(240,))
    for y in range(12,120):
        c=tuple(max(0,min(255,wood[i]+rng.randint(-4,4))) for i in range(3))+(255,)
        pygame.draw.rect(s,c,(2,y,68,1))
    pygame.draw.rect(s,light+(255,),(0,0,72,12))
    pygame.draw.rect(s,dark+(255,),(35,12,2,108))
    pygame.draw.rect(s,dark+(180,),(8,20,28,90),1)
    pygame.draw.rect(s,dark+(180,),(36,20,28,90),1)
    pygame.draw.circle(s,metal+(255,),(28,64),3)
    pygame.draw.circle(s,metal+(255,),(44,64),3)
    pygame.draw.rect(s,dark+(255,),(0,120,72,8))
    return s

def furn_shelf(seed=0):
    s=_fs(80,96); rng=random.Random(seed+11)
    wood=(70,44,18); dark=(40,24,8)
    obj=[(160,30,30),(30,80,160),(30,130,60),(160,130,30)]
    s.fill((dark[0]+10,dark[1]+10,dark[2]+5,200))
    for sy in (20,48,76):
        pygame.draw.rect(s,wood+(255,),(0,sy,80,5))
        x=4
        while x<74:
            ow=rng.randint(6,14); oh=rng.randint(12,24)
            oc=rng.choice(obj); v=rng.randint(-15,15)
            c=tuple(max(0,min(255,oc[i]+v)) for i in range(3))+(255,)
            pygame.draw.rect(s,c,(x,sy-oh,ow,oh))
            x += ow + rng.randint(1,4)
    return s

def furn_cornerstone(seed=0):
    s=_fs(64,64); rng=random.Random(seed+12)
    stone=(110,100,90)
    for y in range(64):
        for x in range(64):
            v=rng.randint(-12,12)
            c=tuple(max(0,min(255,stone[i]+v)) for i in range(3))+(255,)
            s.set_at((x,y),c)
    pygame.draw.rect(s,(50,45,40,255),(0,0,64,64),2)
    fnt = pygame.font.SysFont('serif', 18, bold=True)
    txt = fnt.render("1887", True, (30,25,20))
    s.blit(txt, (32-txt.get_width()//2, 22))
    txt2 = fnt.render("VOSS", True, (30,25,20))
    s.blit(txt2, (32-txt2.get_width()//2, 5))
    return s

def furn_puzzle_panel(seed=0):
    s=_fs(64,80); rng=random.Random(seed+13)
    metal=(80,75,70)
    s.fill(metal+(255,))
    pygame.draw.rect(s,(40,38,35,255),(0,0,64,80),3)
    for i in range(4):
        cx = 10 + i*14
        pygame.draw.circle(s,(50,48,45,255),(cx,40),6)
        pygame.draw.circle(s,(140,130,115,255),(cx,40),5)
        pygame.draw.line(s,(20,15,10,255),(cx,40),(cx,36),1)
    fnt = pygame.font.SysFont('monospace', 10, bold=True)
    txt = fnt.render("ENTER CODE", True, (220,200,170))
    s.blit(txt, (32-txt.get_width()//2, 12))
    pygame.draw.rect(s,(180,30,30,255),(28,60,8,12))
    return s

def furn_keystand(seed=0):
    s=_fs(48,96); rng=random.Random(seed+14)
    stone=(100,90,80)
    for y in range(40,96):
        c=tuple(max(0,min(255,stone[i]+rng.randint(-8,8))) for i in range(3))+(255,)
        pygame.draw.rect(s,c,(8,y,32,1))
    pygame.draw.rect(s,(60,55,50,255),(4,40,40,4))
    pygame.draw.rect(s,(60,55,50,255),(8,92,32,4))
    glow=pygame.Surface((40,40),pygame.SRCALPHA)
    for r in range(20,0,-2):
        pygame.draw.circle(glow,(220,180,40,8),(20,20),r)
    s.blit(glow,(4,18))
    pygame.draw.circle(s,(220,180,40,255),(24,30),5,2)
    pygame.draw.line(s,(220,180,40,255),(24,34),(24,42),3)
    pygame.draw.line(s,(220,180,40,255),(24,40),(28,40),2)
    pygame.draw.line(s,(220,180,40,255),(24,42),(27,42),2)
    return s

# New decorative objects (non‑solid)
def furn_vase(seed=0):
    s=_fs(32,64); rng=random.Random(seed+20)
    clay=(140,100,60); dark=(110,70,35)
    for y in range(20,64):
        t=(y-20)/44
        w=int(10 + 6*math.sin(t*math.pi))
        col=tuple(max(0,min(255,clay[i]+rng.randint(-8,8))) for i in range(3))+(255,)
        pygame.draw.rect(s,col,(16-w,y,w*2,1))
    pygame.draw.ellipse(s,dark+(255,),(14,14,4,8))
    for y in range(0,20):
        c=tuple(max(0,min(255,clay[i]+rng.randint(-6,6))) for i in range(3))+(255,)
        pygame.draw.rect(s,c,(14,y,4,1))
    return s

def furn_rug(seed=0):
    s=_fs(96,48); rng=random.Random(seed+21)
    col1=(120,50,40); col2=(80,30,25); pattern=[col1,col2,(160,100,70)]
    for y in range(48):
        for x in range(96):
            if (x//12 + y//6) % 3 == 0:
                c=pattern[0]
            elif (x//8 + y//8) % 2:
                c=pattern[1]
            else:
                c=pattern[2]
            v=rng.randint(-8,8)
            c=tuple(max(0,min(255,c[i]+v)) for i in range(3))+(120,)
            s.set_at((x,y),c)
    pygame.draw.rect(s,(40,20,15,200),(0,0,96,48),2)
    return s

def furn_painting_small(seed=0):
    s=_fs(64,64); rng=random.Random(seed+22)
    s.fill((180,160,130))
    if rng.random()>0.5:
        for y in range(40,64):
            t=(y-40)/24
            col=(int(30+30*t),int(25+20*t),int(20+15*t))
            pygame.draw.line(s,col,(0,y),(64,y))
        pygame.draw.circle(s,(220,200,100),(32,24),8)
    else:
        points=[(16,20),(48,20),(40,48),(24,48)]
        pygame.draw.polygon(s,(150,30,30),points)
    pygame.draw.rect(s,(100,70,30),(0,0,64,64),4)
    pygame.draw.rect(s,(70,45,15),(2,2,60,60),1)
    return s

# ===== HORROR DECORATION GENERATORS =====

def furn_skull(seed=0):
    s=_fs(32,40); rng=random.Random(seed+30)
    bone=(195,185,165); shadow=(140,130,110); dark=(30,25,20)
    # cranium
    for dy in range(0,24):
        for dx in range(32):
            if (dx-16)**2/100 + (dy-12)**2/80 <= 1:
                v=rng.randint(-10,10)
                c=tuple(max(0,min(255,bone[i]+v)) for i in range(3))+(255,)
                s.set_at((dx,dy),c)
    # eye sockets
    for ex in (10,22):
        pygame.draw.ellipse(s,(0,0,0,255),(ex-4,10,8,7))
        pygame.draw.ellipse(s,dark+(200,),(ex-3,11,6,5))
    # nose
    pygame.draw.polygon(s,dark+(200,),[(16,19),(14,23),(18,23)])
    # jaw/teeth
    pygame.draw.rect(s,shadow+(255,),(8,24,16,8))
    for tx in range(8,24,4):
        pygame.draw.rect(s,dark+(255,),(tx,24,3,6))
    return s

def furn_chains(seed=0):
    s=_fs(16,96); rng=random.Random(seed+31)
    iron=(55,50,45); shine=(90,85,75); rust=(80,40,20)
    for y in range(96):
        t=y/96
        lx=8+int(math.sin(t*math.pi*6)*3)
        col=rust if rng.random()<0.15 else iron
        v=rng.randint(-6,6)
        c=tuple(max(0,min(255,col[i]+v)) for i in range(3))+(255,)
        pygame.draw.rect(s,c,(lx-2,y,4,1))
        if y%8==0:
            pygame.draw.ellipse(s,shine+(200,),(lx-4,y,8,5))
    return s

def furn_blood_pool(seed=0):
    s=_fs(80,32); rng=random.Random(seed+32)
    blood=(110,5,5); dark_blood=(70,2,2)
    for y in range(32):
        for x in range(80):
            t=((x-40)/40)**2+((y-16)/16)**2
            if t<1.0:
                v=rng.randint(-12,12)
                c=(max(0,min(255,blood[0]+v)),max(0,min(4,blood[1])),max(0,min(4,blood[2])),int((1-t)*200))
                s.set_at((x,y),c)
    # drip streaks
    for _ in range(4):
        sx=rng.randint(15,65); sy=rng.randint(0,8)
        pygame.draw.line(s,dark_blood+(150,),(sx,sy),(sx+rng.randint(-2,2),31),2)
    return s

def furn_ritual_circle(seed=0):
    s=_fs(96,96); rng=random.Random(seed+33)
    blood=(120,5,5); chalk=(80,75,70)
    cx,cy=48,48
    # outer circle
    pygame.draw.circle(s,blood+(180,),(cx,cy),44,2)
    pygame.draw.circle(s,blood+(120,),(cx,cy),36,1)
    # pentagram
    pts=[]
    for i in range(5):
        a=math.pi*2/5*i - math.pi/2
        pts.append((cx+int(math.cos(a)*38),cy+int(math.sin(a)*38)))
    order=[0,2,4,1,3,0]
    for i in range(len(order)-1):
        pygame.draw.line(s,blood+(150,),pts[order[i]],pts[order[i+1]],1)
    # runes around the circle
    for i in range(8):
        a=math.pi*2/8*i
        rx=cx+int(math.cos(a)*40); ry=cy+int(math.sin(a)*40)
        pygame.draw.line(s,chalk+(180,),(rx,ry),(rx+rng.randint(-4,4),ry+rng.randint(-4,4)),1)
    return s

def furn_gravestone(seed=0):
    s=_fs(40,80); rng=random.Random(seed+34)
    stone=(85,80,75); dark=(50,45,42); moss=(40,60,30)
    # base
    for y in range(20,80):
        for x in range(6,34):
            v=rng.randint(-12,12)
            c=tuple(max(0,min(255,stone[i]+v)) for i in range(3))+(255,)
            s.set_at((x,y),c)
    # rounded top
    pygame.draw.ellipse(s,stone+(255,),(6,4,28,30))
    # engrave cross
    pygame.draw.line(s,dark+(255,),(20,8),(20,35),2)
    pygame.draw.line(s,dark+(255,),(12,18),(28,18),2)
    # moss patches
    for _ in range(5):
        mx=rng.randint(7,30); my=rng.randint(25,70)
        pygame.draw.ellipse(s,moss+(100,),(mx,my,rng.randint(4,8),rng.randint(3,5)))
    # date text
    try:
        fnt=pygame.font.SysFont('monospace',7)
        txt=fnt.render("1923",True,dark)
        s.blit(txt,(20-txt.get_width()//2,50))
    except: pass
    pygame.draw.rect(s,dark+(200,),(6,20,28,60),1)
    return s

def furn_candle_stub(seed=0):
    s=_fs(12,32); rng=random.Random(seed+35)
    wax=(210,205,190); flame=(235,150,20); dark=(80,60,20)
    for y in range(8,32):
        v=rng.randint(-8,8)
        c=tuple(max(0,min(255,wax[i]+v)) for i in range(3))+(255,)
        pygame.draw.rect(s,c,(3,y,6,1))
    # melted wax drips
    for dx in (2,8):
        for dy in range(14,26,3):
            pygame.draw.rect(s,wax+(180,),(dx,dy,2,4))
    # flame
    for fy in range(0,8):
        t=fy/8; fw=max(1,int(3*(1-t)))
        fc=(int(255*(1-t)+180*t),int(150*(1-t)+50*t),20,int(200*(1-t)))
        pygame.draw.rect(s,fc,(6-fw//2,fy,fw,1))
    pygame.draw.rect(s,dark+(255,),(2,30,8,2))
    return s

def furn_noose(seed=0):
    s=_fs(16,80); rng=random.Random(seed+36)
    rope=(140,110,60); dark=(80,60,28)
    # vertical rope
    for y in range(0,55):
        v=rng.randint(-6,6)
        c=tuple(max(0,min(255,rope[i]+v)) for i in range(3))+(255,)
        pygame.draw.rect(s,c,(7,y,2,1))
    # loop at bottom
    pygame.draw.ellipse(s,rope+(255,),(3,52,10,18),2)
    pygame.draw.ellipse(s,dark+(200,),(5,56,6,10),2)
    return s

def furn_torn_curtain(seed=0):
    s=_fs(32,96); rng=random.Random(seed+37)
    fab=(40,28,20); dark=(25,16,10); tear=(30,22,15)
    # main fabric
    for y in range(96):
        wo=int(math.sin(y*0.15)*2)
        for x in range(2,30):
            if (x+wo)%5==0: c=dark
            else:
                v=rng.randint(-6,6)
                c=tuple(max(0,min(255,fab[i]+v)) for i in range(3))
            s.set_at((x,y),c+(220,))
    # tear lines
    for _ in range(3):
        ty=rng.randint(30,80)
        for i in range(8):
            s.set_at((rng.randint(5,27),ty+i),(0,0,0,0))
    # top rod
    pygame.draw.rect(s,(70,55,35,255),(0,0,32,4))
    return s

def furn_eye_painting(seed=0):
    """A portrait painting where a giant eye stares at you."""
    s=_fs(64,80); rng=random.Random(seed+38)
    s.fill((160,140,110,255))
    # dark background of portrait
    pygame.draw.rect(s,(15,10,12,255),(4,4,56,72))
    # giant eye
    cx,cy=32,36
    # whites
    pygame.draw.ellipse(s,(220,210,200,255),(cx-20,cy-10,40,20))
    # iris
    iris_col=(rng.choice([(30,80,40),(50,30,80),(80,30,30)]))
    pygame.draw.circle(s,iris_col+(255,),(cx,cy),9)
    # pupil
    pygame.draw.circle(s,(0,0,0,255),(cx,cy),5)
    # light reflection
    pygame.draw.circle(s,(255,255,255,200),(cx+3,cy-3),2)
    # veins
    for _ in range(5):
        sx=rng.randint(cx-18,cx-10); sy=rng.randint(cy-8,cy+8)
        pygame.draw.line(s,(200,100,100,120),(sx,sy),(cx-10,cy+rng.randint(-3,3)),1)
    # eyelid lines
    pygame.draw.arc(s,(80,50,30,255),pygame.Rect(cx-20,cy-10,40,20),0,math.pi,2)
    pygame.draw.arc(s,(80,50,30,255),pygame.Rect(cx-20,cy-10,40,20),math.pi,math.pi*2,2)
    # frame
    pygame.draw.rect(s,(100,70,25,255),(0,0,64,80),5)
    pygame.draw.rect(s,(65,42,12,255),(2,2,60,76),1)
    return s

def furn_mirror_cracked(seed=0):
    s=_fs(48,80); rng=random.Random(seed+39)
    frame=(80,55,20); glass=(160,185,210)
    # glass surface
    for y in range(4,76):
        for x in range(4,44):
            v=rng.randint(-8,8)
            c=tuple(max(0,min(255,glass[i]+v)) for i in range(3))+(180,)
            s.set_at((x,y),c)
    # cracks radiating from center
    cx,cy=24,40
    for a in range(0,360,45):
        rad=math.radians(a)
        ex=cx+int(math.cos(rad)*18); ey=cy+int(math.sin(rad)*18)
        pygame.draw.line(s,(20,20,30,255),(cx,cy),(ex,ey),1)
        # sub-cracks
        mx=(cx+ex)//2; my=(cy+ey)//2
        pygame.draw.line(s,(20,20,30,200),(mx,my),(mx+rng.randint(-6,6),my+rng.randint(-6,6)),1)
    # dark center (broken)
    pygame.draw.circle(s,(5,5,8,255),(cx,cy),4)
    # frame
    pygame.draw.rect(s,frame+(255,),(0,0,48,80),4)
    pygame.draw.rect(s,(50,32,8,255),(2,2,44,76),1)
    # blood smear
    pygame.draw.line(s,(100,3,3,120),(8,20),(35,45),3)
    return s

# ========== NEW ASSETS: ESCAPE DOOR / STAIRS / CEILING OBJECTS / FIREPLACE ==========

def furn_escape_door(seed=0):
    """Glowing green-framed escape door with EXIT sign."""
    s = _fs(80, 128); rng = random.Random(seed + 99)
    wood = (40, 80, 40); frame = (20, 160, 60); dark = (10, 30, 10)
    # Door body
    for y in range(128):
        t = y / 128
        c = tuple(max(0, min(255, wood[i] + rng.randint(-6, 6))) for i in range(3)) + (255,)
        pygame.draw.rect(s, c, (4, y, 72, 1))
    # Vertical wood grain
    for gx in range(4, 76, 14):
        pygame.draw.line(s, dark + (80,), (gx, 4), (gx, 124), 1)
    # Frame glow
    for t in range(4):
        a = 255 - t * 40
        pygame.draw.rect(s, frame + (a,), (t, t, 80 - t*2, 128 - t*2), 1)
    # Door knob
    pygame.draw.circle(s, (200, 180, 60, 255), (64, 68), 5)
    pygame.draw.circle(s, (240, 220, 100, 255), (64, 68), 3)
    # EXIT sign panel
    pygame.draw.rect(s, (10, 120, 20, 240), (10, 8, 60, 18))
    pygame.draw.rect(s, frame + (255,), (10, 8, 60, 18), 1)
    # "EXIT" text as pixel art bars
    ex_cols = [(255, 255, 100)] * 4
    bars = [(12,11,4,10),(18,11,1,10),(12,11,16,1),(12,15,16,1),(12,21,16,1),  # E
            (32,11,1,10),(32,11,6,1),(32,15,5,1),(32,21,6,1),                   # X (simplified)
            (44,11,1,10),(47,11,1,10),(44,11,3,1),(44,21,3,1),                  # I
            (54,11,8,1),(58,11,1,10),(54,21,8,1)]                               # T
    for bx,by,bw,bh in bars:
        pygame.draw.rect(s, (255,255,100,255), (bx,by,bw,bh))
    # Pulsing green light aura at bottom
    for i in range(6):
        a = 80 - i * 12
        pygame.draw.rect(s, (20, 200, 50, a), (0, 110 + i, 80, 1))
    return s

def furn_stair_sign(seed=0):
    """Ornate staircase post with directional arrow sign."""
    s = _fs(48, 128); rng = random.Random(seed + 77)
    wood = (90, 55, 20); dark = (50, 28, 8); sign_bg = (200, 175, 110)
    metal = (140, 120, 80)
    # Post
    for y in range(20, 128):
        c = tuple(max(0, min(255, wood[i] + rng.randint(-5, 5))) for i in range(3)) + (255,)
        pygame.draw.rect(s, c, (20, y, 8, 1))
    pygame.draw.rect(s, dark + (255,), (19, 20, 10, 108), 1)
    # Base
    pygame.draw.rect(s, metal + (255,), (10, 118, 28, 10))
    pygame.draw.rect(s, dark + (255,), (10, 118, 28, 10), 1)
    # Ball top
    pygame.draw.circle(s, metal + (255,), (24, 22), 8)
    pygame.draw.circle(s, (180, 160, 100, 255), (21, 19), 3)
    # Sign board
    pygame.draw.rect(s, sign_bg + (240,), (2, 30, 44, 30))
    pygame.draw.rect(s, dark + (255,), (2, 30, 44, 30), 2)
    # Arrow up
    pts = [(24,34),(14,48),(20,48),(20,56),(28,56),(28,48),(34,48)]
    pygame.draw.polygon(s, (60, 40, 10, 255), pts)
    # "STAIRS" micro label
    pygame.draw.rect(s, (60, 40, 10, 200), (6, 62, 36, 4))
    return s

def furn_chandelier(seed=0):
    """Ornate hanging chandelier — rendered tall so it appears near ceiling."""
    s = _fs(96, 128); rng = random.Random(seed + 55)
    gold = (200, 160, 40); dark_gold = (120, 90, 20); candle = (240, 220, 180)
    flame_c = [(255, 180, 20), (255, 120, 10), (255, 240, 80)]
    # Chain links going up
    for cy in range(0, 30, 6):
        pygame.draw.ellipse(s, dark_gold + (220,), (44, cy, 8, 5))
        pygame.draw.ellipse(s, gold + (255,), (44, cy, 8, 5), 1)
    # Main body — ornate ring
    pygame.draw.ellipse(s, dark_gold + (255,), (18, 28, 60, 18))
    pygame.draw.ellipse(s, gold + (255,), (20, 30, 56, 14))
    # Decorative spokes
    for angle_deg in range(0, 360, 45):
        a = math.radians(angle_deg)
        ex = int(48 + math.cos(a) * 28); ey = int(37 + math.sin(a) * 7)
        pygame.draw.line(s, dark_gold + (200,), (48, 37), (ex, ey), 2)
    # Candle arms
    arm_positions = [(14,42),(30,48),(48,50),(66,48),(82,42)]
    for ax, ay in arm_positions:
        pygame.draw.rect(s, dark_gold + (255,), (ax, 36, 2, ay - 36))
        pygame.draw.rect(s, candle + (255,), (ax - 3, ay, 8, 14))
        # Flame
        fc = rng.choice(flame_c)
        pygame.draw.ellipse(s, fc + (220,), (ax - 2, ay - 8, 6, 10))
        pygame.draw.ellipse(s, (255, 240, 150, 180), (ax, ay - 6, 2, 6))
    # Hanging crystal drops
    for dx in range(16, 82, 10):
        dy = 52 + rng.randint(0, 8)
        pygame.draw.line(s, (180, 220, 240, 160), (dx, 50), (dx, dy), 1)
        pygame.draw.ellipse(s, (200, 240, 255, 200), (dx-2, dy, 4, 7))
    # Light glow on floor (bottom of sprite = ambient warmth)
    for i in range(20):
        a = max(0, 60 - i * 3)
        pygame.draw.ellipse(s, (255, 200, 80, a), (8, 80 + i, 80, 6))
    return s

def furn_ceiling_fan(seed=0):
    """Ceiling fan with 4 blades — mounted sprite."""
    s = _fs(96, 96); rng = random.Random(seed + 66)
    wood = (100, 65, 25); hub = (160, 140, 100); dark = (60, 40, 10)
    # Central hub
    pygame.draw.circle(s, hub + (255,), (48, 30), 12)
    pygame.draw.circle(s, dark + (255,), (48, 30), 12, 2)
    pygame.draw.circle(s, (200, 180, 140, 255), (44, 26), 4)
    # Light globe hanging down
    pygame.draw.ellipse(s, (240, 230, 200, 220), (38, 38, 20, 24))
    pygame.draw.ellipse(s, (255, 245, 220, 100), (40, 40, 16, 20))
    pygame.draw.circle(s, (255, 255, 200, 255), (48, 44), 4)
    # 4 fan blades radiating outward
    blade_angles = [0, 90, 180, 270]
    for ba in blade_angles:
        a = math.radians(ba)
        a2 = math.radians(ba + 20)
        cx, cy = 48, 30
        bx1 = int(cx + math.cos(a) * 38); by1 = int(cy + math.sin(a) * 16)
        bx2 = int(cx + math.cos(a2) * 38); by2 = int(cy + math.sin(a2) * 16)
        pts = [(cx + int(math.cos(a)*10), cy + int(math.sin(a)*4)),
               (bx1, by1), (bx2, by2),
               (cx + int(math.cos(a2)*10), cy + int(math.sin(a2)*4))]
        v = rng.randint(-10, 10)
        bc = tuple(max(0, min(255, wood[i] + v)) for i in range(3))
        pygame.draw.polygon(s, bc + (230,), pts)
        pygame.draw.polygon(s, dark + (150,), pts, 1)
    # Chain
    for cy2 in range(0, 18, 4):
        pygame.draw.ellipse(s, hub + (200,), (46, cy2, 4, 4))
    return s

def furn_ceiling_bulb(seed=0):
    """Simple hanging light bulb with warm glow."""
    s = _fs(48, 96); rng = random.Random(seed + 88)
    wire_c = (60, 55, 50)
    bulb_out = (200, 180, 120); bulb_in = (255, 245, 200)
    # Wire
    for wy in range(0, 38):
        pygame.draw.line(s, wire_c + (220,), (24, wy), (24, wy + 1), 1)
    # Bulb socket
    pygame.draw.rect(s, (100, 90, 70, 255), (20, 36, 8, 8))
    pygame.draw.rect(s, (60, 55, 45, 255), (20, 36, 8, 8), 1)
    # Bulb glass
    pygame.draw.ellipse(s, bulb_out + (200,), (14, 42, 20, 26))
    pygame.draw.ellipse(s, bulb_in + (180,), (17, 45, 14, 20))
    # Filament
    pygame.draw.line(s, (255, 200, 80, 255), (21, 52), (24, 56), 1)
    pygame.draw.line(s, (255, 200, 80, 255), (24, 56), (27, 52), 1)
    # Glow halo
    for i in range(8):
        a = max(0, 80 - i * 10)
        pygame.draw.ellipse(s, (255, 220, 100, a), (8 - i, 36 - i, 32 + i*2, 40 + i*2))
    return s

def furn_wall_fireplace(seed=0):
    """Large ornate wall fireplace with roaring fire — wider variant."""
    s = _fs(128, 96); rng = random.Random(seed + 44)
    stone = (95, 85, 72); mortar = (55, 48, 42); mantle = (80, 60, 30)
    # Stone body
    for y in range(96):
        for x in range(128):
            v = rng.randint(-12, 12)
            c = tuple(max(0, min(255, stone[i] + v)) for i in range(3)) + (255,)
            s.set_at((x, y), c)
    # Mortar lines
    for by in range(0, 96, 14):
        pygame.draw.line(s, mortar + (200,), (0, by), (127, by), 1)
    for bx in range(0, 128, 18):
        pygame.draw.line(s, mortar + (160,), (bx, 0), (bx, 96), 1)
    # Mantle shelf
    pygame.draw.rect(s, mantle + (255,), (0, 12, 128, 10))
    pygame.draw.rect(s, (50, 35, 12, 255), (0, 12, 128, 10), 1)
    # Firebox opening
    pygame.draw.rect(s, (6, 4, 2, 255), (18, 22, 92, 74))
    pygame.draw.ellipse(s, (8, 5, 2, 255), (18, 12, 92, 24))
    # Roaring fire — layered flames
    flame_layers = [
        ([(64,90),(24,52),(34,38),(44,58),(56,30),(64,46),(72,30),(84,58),(94,38),(104,52),(104,90)],
         (220, 80, 10, 200)),
        ([(64,90),(32,62),(42,48),(54,62),(64,40),(74,62),(86,48),(96,62),(96,90)],
         (240, 130, 20, 220)),
        ([(64,90),(40,68),(52,56),(64,48),(76,56),(88,68),(88,90)],
         (255, 200, 60, 200)),
        ([(64,90),(50,74),(58,64),(64,56),(70,64),(78,74),(78,90)],
         (255, 240, 150, 180)),
    ]
    for pts, col in flame_layers:
        pygame.draw.polygon(s, col, pts)
    # Ember glow at base
    for ex in range(20, 108, 6):
        er = rng.randint(1, 4)
        pygame.draw.circle(s, (255, 80 + rng.randint(0,100), 10, 180), (ex, 88), er)
    # Decorative mantle objects: small candles
    for cx in (10, 22, 100, 112):
        pygame.draw.rect(s, (220, 200, 160, 255), (cx, 6, 5, 8))
        pygame.draw.ellipse(s, (255, 180, 30, 200), (cx, 3, 5, 5))
    return s

# ========== ENTITY SPRITE ==========
def gen_entity_sprite(kind='stalker'):
    W,H = 64, 128
    s = _fs(W,H)
    if kind == 'stalker':
        body=(20,8,8); skin=(180,160,140); eye=(220,40,40); cloak=(15,5,5)
    elif kind == 'wraith':
        body=(60,60,90); skin=(180,180,210); eye=(120,180,255); cloak=(30,30,55)
    elif kind == 'watcher':
        body=(10,10,20); skin=(140,140,160); eye=(255,240,60); cloak=(8,8,15)
    elif kind == 'crawler':
        # Low to the ground — use bottom half mostly
        body=(30,20,5); skin=(140,120,80); eye=(200,180,20); cloak=(20,14,3)
    elif kind == 'phantom':
        body=(80,0,80); skin=(200,180,220); eye=(255,100,255); cloak=(50,0,60)
    elif kind == 'brute':
        body=(40,10,5); skin=(200,160,130); eye=(255,80,20); cloak=(30,8,3)
    else:
        body=(15,15,15); skin=(100,90,80); eye=(255,220,80); cloak=(8,8,8)

    # ── Scissors: long-limbed, metallic sheen ────────────────────────────────
    if kind == 'scissors':
        W2, H2 = 64, 128
        s2 = _fs(W2, H2)
        metal_dark  = (35, 60, 55)
        metal_light = (90, 160, 145)
        blade_col   = (120, 200, 180)
        eye_col     = (255, 80, 80)
        cx2 = W2 // 2
        # Body / torso (elongated, slightly reflective)
        for y in range(28, 110):
            t = (y - 28) / 82
            w = int(8 + 6 * math.sin(t * math.pi))
            v = random.randint(-8, 8)
            c = tuple(max(0, min(255, metal_dark[i] + v)) for i in range(3)) + (255,)
            pygame.draw.rect(s2, c, (cx2 - w, y, w * 2, 1))
        # Head
        for dy in range(-10, 10):
            for dx in range(-9, 9):
                if (dx * dx) / 81 + (dy * dy) / 100 <= 1:
                    v = random.randint(-10, 20)
                    c = tuple(max(0, min(255, metal_light[i] + v)) for i in range(3)) + (255,)
                    s2.set_at((cx2 + dx, 20 + dy), c)
        # Glowing red eyes
        for ex in (-4, 4):
            pygame.draw.circle(s2, eye_col + (255,), (cx2 + ex, 18), 2)
            for r in range(5, 1, -1):
                a = max(0, 90 - r * 16)
                gs = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
                pygame.draw.circle(gs, eye_col + (a,), (r, r), r)
                s2.blit(gs, (cx2 + ex - r, 18 - r))
        # Long blade-arms — two pairs of scissor blades
        for side, sign in ((-1, -1), (1, 1)):
            base_x = cx2 + sign * 10
            # Upper blade
            pts_up = [
                (base_x, 36),
                (base_x + sign * 30, 24),
                (base_x + sign * 32, 28),
                (base_x + sign * 2,  40),
            ]
            pygame.draw.polygon(s2, blade_col + (230,), pts_up)
            pygame.draw.polygon(s2, metal_dark + (180,), pts_up, 1)
            # Lower blade
            pts_dn = [
                (base_x, 40),
                (base_x + sign * 30, 52),
                (base_x + sign * 32, 48),
                (base_x + sign * 2,  36),
            ]
            pygame.draw.polygon(s2, blade_col + (200,), pts_dn)
            pygame.draw.polygon(s2, metal_dark + (180,), pts_dn, 1)
            # Thin spider legs downward
            for leg in range(3):
                lx = base_x + sign * (6 + leg * 8)
                for yy in range(70, 115, 2):
                    v = random.randint(-6, 6)
                    c = tuple(max(0, min(255, metal_dark[i] + v)) for i in range(3)) + (220,)
                    pygame.draw.rect(s2, c, (lx - 1, yy, 2, 2))
        return s2

    if kind == 'crawler':
        # Draw as hunched low creature — body starts at y=60
        for y in range(70,128):
            t=(y-70)/58
            w=int(W*0.35 + W*0.1*t)
            cx2=W//2+int(math.sin(t*5)*3)
            c=tuple(max(0,min(255,cloak[i]+random.randint(-6,6))) for i in range(3))+(240,)
            pygame.draw.rect(s,c,(cx2-w,y,w*2,1))
        # small hunched head
        hr=8
        for dy in range(-hr,hr):
            for dx in range(-hr+2,hr-2):
                if (dx*dx)/(hr-2)**2+(dy*dy)/hr**2<=1:
                    v=random.randint(-15,5)
                    c=tuple(max(0,min(255,skin[i]+v)) for i in range(3))+(255,)
                    s.set_at((W//2+dx,64+dy),c)
        for ex in (-3,3):
            pygame.draw.circle(s,eye+(255,),(W//2+ex,62),2)
        # many limbs
        for ax in (-W//3,W//3,-W//5,W//5):
            for y in range(80,116,2):
                xp=W//2+ax+int(math.sin(y*0.3)*3)
                c=tuple(max(0,min(255,cloak[i]+random.randint(-8,8))) for i in range(3))+(220,)
                pygame.draw.rect(s,c,(xp-2,y,3,2))
        return s

    if kind == 'phantom':
        # Semi-transparent, wispy
        for y in range(20,128):
            t=(y-20)/108
            w=int(W*0.2+W*0.2*t+math.sin(t*12)*4)
            cx2=W//2
            a=int(180*(1-t*0.3))
            c=tuple(max(0,min(255,cloak[i]+random.randint(-10,10))) for i in range(3))+(a,)
            pygame.draw.rect(s,c,(cx2-w,y,w*2,1))
        # glowing head
        hr=11
        for dy in range(-hr,hr):
            for dx in range(-hr+2,hr-2):
                if (dx*dx)/(hr-2)**2+(dy*dy)/hr**2<=1:
                    v=random.randint(-10,20)
                    c=tuple(max(0,min(255,skin[i]+v)) for i in range(3))+(210,)
                    s.set_at((W//2+dx,18+dy),c)
        for ex in (-5,5):
            for r in range(6,1,-1):
                a=90-r*12
                gs=pygame.Surface((r*2,r*2),pygame.SRCALPHA)
                pygame.draw.circle(gs,eye+(a,),(r,r),r)
                s.blit(gs,(W//2+ex-r,16-r))
            pygame.draw.circle(s,eye+(255,),(W//2+ex,16),2)
        return s

    if kind == 'brute':
        # Much wider, bulkier
        for y in range(22,128):
            t=(y-22)/106
            w=int(W*0.38+W*0.12*t)
            cx2=W//2
            c=tuple(max(0,min(255,cloak[i]+random.randint(-5,5))) for i in range(3))+(255,)
            pygame.draw.rect(s,c,(cx2-w,y,w*2,1))
        hr=14
        for dy in range(-hr,hr):
            for dx in range(-hr+1,hr-1):
                if (dx*dx)/(hr-1)**2+(dy*dy)/hr**2<=1:
                    v=random.randint(-12,5)
                    c=tuple(max(0,min(255,skin[i]+v)) for i in range(3))+(255,)
                    s.set_at((W//2+dx,16+dy),c)
        for ex in (-5,5):
            pygame.draw.circle(s,eye+(255,),(W//2+ex,14),3)
        # Big arms
        for ax in (-W//3,W//3):
            for y in range(28,90):
                xp=W//2+ax+int(math.sin((y-28)*0.08)*3)
                c=tuple(max(0,min(255,cloak[i]+random.randint(-8,8))) for i in range(3))+(255,)
                pygame.draw.rect(s,c,(xp-5,y,10,1))
        return s

    # Default humanoid (stalker/wraith/watcher)
    for y in range(28,128):
        t = (y-28)/100
        w = int(W*0.25 + W*0.15*t + math.sin(t*8)*1.5)
        cx2 = W//2
        c = tuple(max(0,min(255,cloak[i]+random.randint(-6,6))) for i in range(3))+(240,)
        pygame.draw.rect(s, c, (cx2-w, y, w*2, 1))
    for y in range(28,128):
        t = (y-28)/100; w = int(W*0.25 + W*0.15*t)
        s.set_at((W//2-w, y), (0,0,0,255))
        s.set_at((W//2+w-1, y), (0,0,0,255))
    hr = 12
    for dy in range(-hr, hr):
        for dx in range(-hr+2, hr-2):
            if (dx*dx)/(hr-2)**2 + (dy*dy)/hr**2 <= 1:
                v = random.randint(-15,5)
                c = tuple(max(0,min(255,skin[i]+v)) for i in range(3))+(255,)
                s.set_at((W//2+dx, 18+dy), c)
    for ex in (-4, 4):
        pygame.draw.circle(s, eye+(255,), (W//2+ex, 16), 2)
        for r in range(5,1,-1):
            a = 80 - r*15
            gs = pygame.Surface((r*2,r*2), pygame.SRCALPHA)
            pygame.draw.circle(gs, eye+(a,), (r,r), r)
            s.blit(gs, (W//2+ex-r, 16-r))
    pygame.draw.line(s, (10,5,5,255), (W//2-4, 24), (W//2+4, 24), 1)
    for ax in (-W//4, W//4):
        for y in range(34, 80):
            x = W//2 + ax + int(math.sin((y-34)*0.1)*2)
            c = tuple(max(0,min(255,cloak[i]+random.randint(-8,8))) for i in range(3))+(240,)
            pygame.draw.rect(s, c, (x-2, y, 4, 1))
        pygame.draw.circle(s, skin+(220,), (W//2+ax, 82), 3)
        for fx in range(-3,4,2):
            pygame.draw.line(s, skin+(180,), (W//2+ax+fx, 82), (W//2+ax+fx, 88), 1)
    return s


# ========== ITEMS / NOTES / PUZZLES ==========
ITEMS = {
    'flashlight': {'name':'Flashlight','desc':'F to toggle.','icon':'F'},
    'key_second': {'name':'Stairwell Key','desc':'Opens the stairs to the Second Floor.','icon':'K'},
    'key_third':  {'name':'Attic Key','desc':'Opens the stairs to the Attic.','icon':'K'},
    'key_exit':   {'name':'Front Door Key','desc':'Opens the way out of this place.','icon':'K'},
    'remedy':     {'name':'Calming Remedy','desc':'Restores sanity.','icon':'R'},
    'bandage':    {'name':'Old Bandage','desc':'Restores health.','icon':'H'},
    'medallion':  {'name':'Voss Medallion','desc':'Family crest.','icon':'O'},
    'note_g1':    {'name':"Child's Drawing",        'desc':"Crayon: two children, a tall house, a red figure\nbehind a tree. One child is crossed out.",'icon':'N'},
    'note_g2':    {'name':"Doctor's Report",         'desc':"Patient: persistent false memory construction.\nThird visit this year. Avoid the property.",'icon':'N'},
    'note_g3':    {'name':"Builder's Plaque",        'desc':"This house was built in the YEAR carved on\nthe foundation cornerstone. Use it well.",'icon':'N'},
    'note_g4':    {'name':"Recipe Card (back)",      'desc':"She was never real. I made her so I would\nnot be alone here. Forgive me.",'icon':'N'},
    'note_s1':    {'name':"Elara's Diary p.3",       'desc':"MARCH FOURTEENTH —\nHe came back today but he doesn't know it.\nWrite the day-and-month as four digits.",'icon':'N'},
    'note_s2':    {'name':"Unsigned Letter",         'desc':"If you're reading this, you stayed too long.\nThe memories aren't yours — they're the house's.",'icon':'N'},
    'note_s3':    {'name':"Newspaper Clipping",      'desc':"VOSS ESTATE — local man found wandering\nfor the third decade. No sister on record.",'icon':'N'},
    'note_s4':    {'name':"Telegram, 1987",          'desc':"WE NEVER HAD A DAUGHTER STOP\nPLEASE STOP",'icon':'N'},
    'note_t1':    {'name':"Music Box Note",          'desc':"The box plays exactly THREE notes\nbefore it stops. The fourth note is wrong.",'icon':'N'},
    'note_t2':    {'name':"Your Own Writing",        'desc':"I am not going to find her.\nShe was never here. And yet —",'icon':'N'},
    'note_t3':    {'name':"Final Confession",        'desc':"I built this place so you would never leave.\nThe code on the gate is the year I died: 1923.",'icon':'N'},
}

PUZZLES = {
    'ground_panel': {
        'code':'1887',
        'hint':"Year on the foundation cornerstone (look for stone block engraved with year)",
        'reward':'key_second',
        'reward_msg':"The panel slides open. A KEY is revealed!",
    },
    'second_panel': {
        'code':'0314',
        'hint':"Date on Elara's Memorial Stone (2nd floor cornerstone)\nand in Elara's Diary — day-and-month as four digits\n(March 14th = 0314)",
        'reward':'key_third',
        'reward_msg':"The panel clicks. The Attic Key gleams within!",
    },
    'third_panel': {
        'code':'1923',
        'hint':"Year mentioned in the Final Confession",
        'reward':'key_exit',
        'reward_msg':"The mechanism whirrs. The Front Door Key falls into your hand!",
    },
}

ITEM_PLACEMENTS = [
    ('ground','note_g1', 3, 3),
    ('ground','note_g2', 16, 7),
    ('ground','note_g3', 7, 11),
    ('ground','note_g4', 30, 16),
    ('ground','bandage', 24, 3),
    ('ground','remedy',  10, 16),
    ('second','note_s1', 4, 7),
    ('second','note_s2', 16, 3),
    ('second','note_s3', 28, 7),
    ('second','note_s4', 8, 15),
    ('second','bandage', 22, 14),
    ('second','remedy',  20, 3),
    ('third','note_t1', 9, 3),
    ('third','note_t2', 18, 3),
    ('third','note_t3', 8, 7),
    ('third','medallion', 22, 11),
    ('third','remedy',  3, 11),
]

STAIR_DEFS = {
    ('ground','S'):  ('second',  'T', 4.5, 11.5, 0.0,  'key_second', "Stairs to Second Floor"),
    ('ground','X'):  ('outside', 'X', 14.5, 8.5, 0.0,  'key_exit',   "Front Door (Escape)"),
    ('second','T'):  ('ground',  'S', 30.5, 14.5, math.pi, None,     "Stairs Down to Ground Floor"),
    ('second','S'):  ('third',   's', 4.5, 3.5,   0.0,  'key_third', "Stairs to Attic"),
    ('third','s'):   ('second',  'S', 36.5,10.5, math.pi, None,      "Stairs Down to Second Floor"),
    ('third','X'):   ('outside', 'X', 14.5, 8.5, 0.0,  'key_exit',   "Hidden Exit"),
    ('outside','X'): ('ground',  'X', 28.5,16.5, math.pi, None,      "Back Inside"),
}

CHAPTER_INTROS = [
    ("CHAPTER I","WAKING IN THE DARK",
     "You wake in the foyer of a house you may have built.\n"
     "A torn note: 'Don't trust the house. Don't trust me either.'\n\n"
     "OBJECTIVE: Find all 4 NOTES on this floor.\n"
     "Use the clue from the cornerstone to open the\n"
     "PUZZLE PANEL and retrieve the Stairwell Key."),
    ("CHAPTER II","THE FIRST MEMORY",
     "The second floor smells of old perfume and rust.\n"
     "Mirrors here move half a second late.\n\n"
     "OBJECTIVE: Find all 4 NOTES.\n"
     "Elara's Diary holds a date — use it on the\n"
     "PUZZLE PANEL to obtain the Attic Key."),
    ("CHAPTER III","THE TRUTH ABOVE",
     "The attic creaks under your weight.\n"
     "Something has been waiting up here for years.\n\n"
     "OBJECTIVE: Find all 3 NOTES and the Medallion.\n"
     "The Final Confession reveals the year — use it on\n"
     "the last PUZZLE PANEL to claim the Front Door Key."),
    ("CHAPTER IV","ESCAPE",
     "You have everything you came for.\n"
     "Or everything the house wanted you to take.\n\n"
     "OBJECTIVE: Reach the GARDEN and walk to the GATE."),
]

WALL_WRITINGS = ["GET OUT","SHE LIED","NOT YOUR SISTER","YOU CAME BACK",
                 "ROOM 7 IS WRONG","IT KNOWS YOUR NAME","YOU ARE THE HOUSE"]
WHISPERS = ["...stay...","...you built this...","...she isn't real...",
            "...remember...","...look behind you...","...the house loves you..."]

# ========== FURNITURE LAYOUT (solid + decorative) ==========
FURNITURE_LAYOUT = [
    # ===== GROUND FLOOR =====
    # Foyer/entry area (cols 1-5, rows 1-4) - open space, keep clear near doors
    ('ground','candelabra', 1.5, 1.5, 0.40, False),
    ('ground','armchair',   1.5, 3.5, 0.50, True),
    ('ground','fireplace',  3.5, 1.2, 0.50, False),   # decorative against wall
    ('ground','candle_stub',1.8, 2.5, 0.20, False),

    # Library area (cols 7-12, rows 1-4)
    ('ground','desk',       8.5, 2.5, 0.50, True),
    ('ground','chair',      8.5, 3.5, 0.40, True),
    ('ground','shelf',      9.5, 1.3, 0.55, False),  # against north wall, decorative
    ('ground','candle_stub',11.5,1.5, 0.18, False),
    ('ground','eye_painting',7.5,1.2, 0.50, False),  # hangs on wall area

    # Dining room corridor (cols 20-27, rows 1-4) - keep center clear
    ('ground','table',     22.5, 2.5, 0.40, True),
    ('ground','chair',     21.5, 2.5, 0.40, True),
    ('ground','chair',     23.5, 2.5, 0.40, True),
    ('ground','candelabra',22.5, 1.4, 0.40, False),
    ('ground','blood_pool',20.5, 3.5, 0.22, False),  # dramatic find

    # East wing (cols 30-36, rows 1-4)
    ('ground','clock',     31.5, 1.5, 0.80, True),
    ('ground','dresser',   33.5, 1.5, 0.55, True),
    ('ground','torn_curtain',35.5,1.5,0.60, False),

    # Cornerstone room (cols 6-9, rows 8-10)
    ('ground','cornerstone', 7.5, 8.5, 0.45, True),
    ('ground','candle_stub', 6.8, 9.2, 0.18, False),
    ('ground','candle_stub', 8.2, 9.2, 0.18, False),

    # Puzzle panel area (col ~28, row ~12)
    ('ground','puzzle_panel', 28.5, 12.5, 0.50, True),
    ('ground','candle_stub', 27.5, 12.5, 0.18, False),
    ('ground','ritual_circle',26.5,14.5, 0.35, False),

    # Hallway area (cols 7-15, rows 6-10) - keep center walkways CLEAR
    ('ground','shelf',      8.5, 11.5, 0.55, True),   # against wall
    ('ground','shelf',     10.5, 11.5, 0.55, True),
    ('ground','clock',     18.5, 11.5, 0.80, True),
    ('ground','noose',     14.5, 6.5, 0.50, False),   # hanging in hall
    ('ground','blood_pool',13.5,10.5, 0.22, False),

    # South area (rows 14-16)
    ('ground','armchair',  18.5, 15.5, 0.50, True),
    ('ground','torn_curtain',17.5,14.8,0.60, False),
    ('ground','eye_painting',19.5,14.8,0.45, False),
    ('ground','chains',    24.5, 15.0, 0.40, False),
    ('ground','mirror_cracked',30.5,15.5,0.55,False),
    ('ground','candle_stub',31.5,16.5,0.18, False),

    # GROUND DECORATIVE scattered horror
    ('ground','candle_stub', 4.5, 5.5, 0.18, False),
    ('ground','blood_pool',  5.5, 5.5, 0.22, False),
    ('ground','ritual_circle',24.5,8.5,0.30, False),

    # ===== SECOND FLOOR =====
    # Bedrooms west (cols 1-5, rows 1-4)
    ('second','bed',        2.5, 1.8, 0.60, True),
    ('second','dresser',    4.5, 1.5, 0.55, True),
    ('second','candle_stub',1.5, 3.5, 0.18, False),

    # Middle bedrooms (cols 7-12)
    ('second','bed',        8.5, 1.8, 0.60, True),
    ('second','wardrobe',  10.5, 1.5, 0.65, True),
    ('second','torn_curtain',7.5,1.3, 0.55, False),
    ('second','candle_stub', 9.5,3.5, 0.18, False),

    # East bedrooms (cols 14-20)
    ('second','bed',       15.5, 1.8, 0.60, True),
    ('second','dresser',   17.5, 1.5, 0.55, True),
    ('second','eye_painting',14.5,1.2,0.50, False),
    ('second','mirror_cracked',18.5,3.5,0.55,False),

    # Far east (cols 22-30)
    ('second','bed',       23.5, 1.8, 0.60, True),
    ('second','wardrobe',  25.5, 1.5, 0.65, True),
    ('second','armchair',  30.5, 2.5, 0.50, True),
    ('second','clock',     28.5, 1.5, 0.80, True),
    ('second','candle_stub',22.5,3.5, 0.18, False),
    ('second','blood_pool',23.5,3.5, 0.22, False),

    # Second floor cornerstone (the 'c' marker is at col 4, row 7 = x=4,y=7 → furniture at 4.5,7.5)
    ('second','cornerstone', 4.5, 7.5, 0.45, True),
    ('second','candle_stub', 3.8, 8.2, 0.18, False),
    ('second','candle_stub', 5.2, 8.2, 0.18, False),

    # Second puzzle panel
    ('second','puzzle_panel', 25.5, 7.5, 0.50, True),
    ('second','ritual_circle',24.5,9.5,0.35, False),
    ('second','candle_stub', 26.5,7.5, 0.18, False),

    # Middle hallway (cols 1-15, rows 6-8) - keep clear
    ('second','shelf',      7.5, 6.5, 0.55, True),
    ('second','shelf',     13.5, 6.5, 0.55, True),
    ('second','noose',      3.5, 6.5, 0.50, False),
    ('second','chains',    11.5, 6.5, 0.35, False),
    ('second','blood_pool', 9.5, 7.5, 0.22, False),

    # South bedrooms (rows 13-16)
    ('second','bed',        9.5,14.5, 0.60, True),
    ('second','dresser',   11.5,14.5, 0.55, True),
    ('second','bed',       17.5,14.5, 0.60, True),
    ('second','dresser',   19.5,14.5, 0.55, True),
    ('second','bed',       24.5,14.5, 0.60, True),
    ('second','armchair',   3.5,15.5, 0.50, True),
    ('second','candle_stub',22.5,15.5,0.18, False),
    ('second','eye_painting',25.5,14.8,0.45,False),
    ('second','torn_curtain',29.5,14.8,0.55,False),

    # SECOND decorative horror
    ('second','blood_pool',  2.5,12.5, 0.22, False),
    ('second','ritual_circle',20.5,7.5,0.30,False),

    # ===== THIRD FLOOR (ATTIC) =====
    # West shelves (cols 1-7)
    ('third','shelf',       2.5, 1.5, 0.55, True),
    ('third','shelf',       4.5, 1.5, 0.55, True),
    ('third','wardrobe',    2.5, 3.5, 0.65, True),
    ('third','chains',      6.5, 1.5, 0.40, False),

    # Central attic
    ('third','dresser',    10.5, 3.5, 0.55, True),
    ('third','candelabra', 13.5, 1.5, 0.40, False),
    ('third','desk',       18.5, 3.5, 0.50, True),
    ('third','chair',      19.5, 3.5, 0.40, True),
    ('third','eye_painting',15.5,1.2, 0.50, False),
    ('third','blood_pool', 16.5, 2.5, 0.22, False),

    # East attic
    ('third','clock',      27.5, 3.5, 0.80, True),
    ('third','mirror_cracked',25.5,1.5,0.55,False),
    ('third','noose',      23.5, 1.5, 0.50, False),

    # Lower attic rooms
    ('third','armchair',   10.5, 7.5, 0.50, True),
    ('third','table',      12.5, 7.5, 0.40, True),
    ('third','armchair',   14.5, 7.5, 0.50, True),
    ('third','candelabra', 16.5, 7.5, 0.40, False),
    ('third','ritual_circle',9.5,9.5, 0.40, False),
    ('third','blood_pool', 11.5, 9.5, 0.22, False),

    # Final puzzle room (cols 18-28, rows 10-12)
    ('third','puzzle_panel', 18.5, 11.5, 0.50, True),
    ('third','fireplace',   24.5, 11.5, 0.50, False),
    ('third','shelf',        4.5, 11.5, 0.55, True),
    ('third','ritual_circle',20.5,11.5,0.35, False),
    ('third','candle_stub', 17.5,11.5, 0.18, False),
    ('third','candle_stub', 19.5,11.5, 0.18, False),
    ('third','chains',      22.5,11.5, 0.35, False),
    ('third','gravestone',  26.5,11.5, 0.60, True),  # eerie prop
    ('third','gravestone',  27.5,11.5, 0.60, True),

    # ===== CEILING OBJECTS — dense coverage all floors =====
    # --- GROUND FLOOR ---
    # Top rooms (row 1-4): chandeliers + fans in every room
    ('ground','chandelier',  3.5, 2.5, 0.60, False),   # west foyer
    ('ground','chandelier',  9.5, 2.5, 0.60, False),   # room 2
    ('ground','chandelier', 17.5, 2.5, 0.60, False),   # room 3
    ('ground','chandelier', 22.5, 2.5, 0.60, False),   # room 4
    ('ground','chandelier', 29.5, 2.5, 0.60, False),   # room 5
    ('ground','chandelier', 35.5, 2.5, 0.60, False),   # east room
    # Mid corridor (row 6-9): fans + bulbs
    ('ground','ceiling_fan',  5.5, 7.5, 0.50, False),
    ('ground','ceiling_fan', 12.5, 7.5, 0.50, False),
    ('ground','ceiling_fan', 22.5, 7.5, 0.50, False),
    ('ground','ceiling_fan', 35.5, 7.5, 0.50, False),
    ('ground','ceiling_bulb', 8.5, 6.5, 0.32, False),
    ('ground','ceiling_bulb',18.5, 6.5, 0.32, False),
    ('ground','ceiling_bulb',30.5, 6.5, 0.32, False),
    ('ground','ceiling_bulb', 5.5, 9.5, 0.32, False),
    ('ground','ceiling_bulb',12.5, 9.5, 0.32, False),
    ('ground','ceiling_bulb',20.5, 9.5, 0.32, False),
    # South rooms (row 11-17): chandeliers + fans + bulbs
    ('ground','chandelier',  4.5,12.5, 0.60, False),
    ('ground','chandelier', 13.5,12.5, 0.60, False),
    ('ground','chandelier', 28.5,13.5, 0.60, False),
    ('ground','ceiling_fan',  4.5,16.5, 0.50, False),
    ('ground','ceiling_fan', 13.5,16.5, 0.50, False),
    ('ground','ceiling_bulb', 8.5,12.5, 0.32, False),
    ('ground','ceiling_bulb',20.5,12.5, 0.32, False),
    ('ground','ceiling_bulb',32.5,12.5, 0.32, False),
    ('ground','ceiling_bulb',28.5,16.5, 0.32, False),
    ('ground','ceiling_bulb',34.5,16.5, 0.32, False),

    # --- SECOND FLOOR ---
    # Top rooms (row 1-4)
    ('second','chandelier',  2.5, 2.5, 0.60, False),
    ('second','chandelier',  8.5, 2.5, 0.60, False),
    ('second','chandelier', 15.5, 2.5, 0.60, False),
    ('second','chandelier', 22.5, 2.5, 0.60, False),
    ('second','chandelier', 29.5, 2.5, 0.60, False),
    ('second','chandelier', 35.5, 2.5, 0.60, False),
    ('second','ceiling_bulb', 5.5, 3.5, 0.32, False),
    ('second','ceiling_bulb',12.5, 3.5, 0.32, False),
    ('second','ceiling_bulb',19.5, 3.5, 0.32, False),
    ('second','ceiling_bulb',26.5, 3.5, 0.32, False),
    ('second','ceiling_bulb',33.5, 3.5, 0.32, False),
    # Mid corridor (row 5-9)
    ('second','ceiling_fan',  4.5, 7.5, 0.50, False),
    ('second','ceiling_fan', 10.5, 7.5, 0.50, False),
    ('second','ceiling_fan', 17.5, 7.5, 0.50, False),
    ('second','ceiling_fan', 24.5, 7.5, 0.50, False),
    ('second','ceiling_fan', 31.5, 7.5, 0.50, False),
    ('second','ceiling_bulb',  7.5, 6.5, 0.32, False),
    ('second','ceiling_bulb', 14.5, 6.5, 0.32, False),
    ('second','ceiling_bulb', 21.5, 6.5, 0.32, False),
    ('second','ceiling_bulb', 28.5, 6.5, 0.32, False),
    # South section (row 10-17)
    ('second','chandelier',  4.5,11.5, 0.60, False),
    ('second','chandelier', 20.5,11.5, 0.60, False),
    ('second','chandelier', 33.5,11.5, 0.60, False),
    ('second','ceiling_fan',  4.5,15.5, 0.50, False),
    ('second','ceiling_fan', 12.5,15.5, 0.50, False),
    ('second','ceiling_fan', 20.5,15.5, 0.50, False),
    ('second','ceiling_fan', 28.5,15.5, 0.50, False),
    ('second','ceiling_bulb',  8.5,14.5, 0.32, False),
    ('second','ceiling_bulb', 16.5,14.5, 0.32, False),
    ('second','ceiling_bulb', 24.5,14.5, 0.32, False),
    ('second','ceiling_bulb', 34.5,14.5, 0.32, False),

    # --- THIRD FLOOR (ATTIC) ---
    # Top rooms (row 1-4)
    ('third','chandelier',  3.5, 2.5, 0.60, False),
    ('third','chandelier', 10.5, 2.5, 0.60, False),
    ('third','chandelier', 18.5, 2.5, 0.60, False),
    ('third','chandelier', 25.5, 2.5, 0.60, False),
    ('third','ceiling_bulb',  6.5, 3.5, 0.32, False),
    ('third','ceiling_bulb', 14.5, 3.5, 0.32, False),
    ('third','ceiling_bulb', 22.5, 3.5, 0.32, False),
    # Open mid hall (row 6-9)
    ('third','ceiling_fan',  5.5, 7.5, 0.50, False),
    ('third','ceiling_fan', 12.5, 7.5, 0.50, False),
    ('third','ceiling_fan', 19.5, 7.5, 0.50, False),
    ('third','ceiling_fan', 26.5, 7.5, 0.50, False),
    ('third','ceiling_bulb',  9.5, 7.5, 0.32, False),
    ('third','ceiling_bulb', 16.5, 7.5, 0.32, False),
    ('third','ceiling_bulb', 23.5, 7.5, 0.32, False),
    # Lower rooms (row 10-13)
    ('third','chandelier',  4.5,11.5, 0.60, False),
    ('third','chandelier', 13.5,11.5, 0.60, False),
    ('third','chandelier', 21.5,11.5, 0.60, False),
    ('third','ceiling_bulb',  8.5,11.5, 0.32, False),
    ('third','ceiling_bulb', 17.5,11.5, 0.32, False),
    ('third','ceiling_bulb', 25.5,11.5, 0.32, False),

    # ===== NEW: ESCAPE DOORS =====
    # Ground floor X escape marker area
    ('ground','escape_door', 35.5,17.5, 0.85, False),
    # Third floor X escape marker area
    ('third','escape_door',  24.5,11.8, 0.85, False),

    # ===== NEW: STAIR SIGNS near S markers =====
    ('ground','stair_sign',  28.5,16.8, 0.55, False),  # near ground S stair
    ('second','stair_sign',  35.5,10.5, 0.55, False),  # near second S stair
    ('third', 'stair_sign',  14.5,10.5, 0.55, False),  # near third s stair

    # ===== NEW: EXTRA WALL FIREPLACE =====
    # Cozy bedroom fireplace on second floor (south bedrooms)
    ('second','wall_fireplace', 6.5,14.5, 0.55, False),

    # THIRD horror scatter
    ('third','blood_pool',  7.5, 3.5, 0.22, False),
    ('third','torn_curtain', 3.5, 6.5, 0.55, False),
    ('third','noose',        6.5, 7.5, 0.40, False),
]

FURN_GENS = {
    'chair': furn_chair, 'table': furn_table, 'bed': furn_bed,
    'dresser': furn_dresser, 'armchair': furn_armchair, 'candelabra': furn_candelabra,
    'clock': furn_clock, 'fireplace': furn_fireplace, 'desk': furn_desk,
    'wardrobe': furn_wardrobe, 'shelf': furn_shelf, 'cornerstone': furn_cornerstone,
    'puzzle_panel': furn_puzzle_panel, 'keystand': furn_keystand,
    'vase': furn_vase, 'rug': furn_rug, 'painting_small': furn_painting_small,
    # Horror
    'skull': furn_skull, 'chains': furn_chains, 'blood_pool': furn_blood_pool,
    'ritual_circle': furn_ritual_circle, 'gravestone': furn_gravestone,
    'candle_stub': furn_candle_stub, 'noose': furn_noose,
    'torn_curtain': furn_torn_curtain, 'eye_painting': furn_eye_painting,
    'mirror_cracked': furn_mirror_cracked,
    # New assets
    'escape_door': furn_escape_door, 'stair_sign': furn_stair_sign,
    'chandelier': furn_chandelier, 'ceiling_fan': furn_ceiling_fan,
    'ceiling_bulb': furn_ceiling_bulb, 'wall_fireplace': furn_wall_fireplace,
}

FURN_SOLID = {'chair','table','bed','dresser','armchair','clock','fireplace',
              'desk','wardrobe','shelf','cornerstone','puzzle_panel','keystand',
              'gravestone'}

# ========== SPRITE CLASSES ==========
class Sprite:
    def __init__(self, x, y, color=(200,200,200), label='', item_id=None):
        self.x = x + 0.5 if isinstance(x,int) else x
        self.y = y + 0.5 if isinstance(y,int) else y
        self.color = color
        self.label = label
        self.item_id = item_id
        self.surf = None
        self.h_scale = 1.0
        self.y_off = 0.0
        self.solid = False
        self.kind = 'item'
        self.tile_pos = (int(self.x), int(self.y))
        self.interact = None

class FurnitureSprite(Sprite):
    def __init__(self, x, y, surf, kind, h_scale=1.0, solid=True, interact=None):
        super().__init__(x, y, label=kind)
        self.surf = surf
        self.h_scale = h_scale
        self.solid = solid
        self.kind = 'furn'
        self.interact = interact
        self.tile_pos = (int(self.x), int(self.y))

# ========== PLAYER ==========
class Player:
    def __init__(self, x, y, angle=0.0):
        self.x=x; self.y=y; self.angle=angle
        self.pitch=0.0          # vertical camera offset in pixels (+ = look up, - = look down)
        self.health=100.0; self.sanity=100.0; self.stamina=100.0; self.noise=0.0
        self.flashlight=1
        self.inventory=['flashlight']
        self.notes_collected=set()
        self.puzzles_solved=set()
        self.step_timer=0.0

    def move(self, grid, dx, dy, solid_tiles=None):
        rows=len(grid)
        nx=self.x+dx; ny=self.y+dy
        ix=int(nx); iy=int(self.y)
        if 0<=iy<rows and 0<=ix<len(grid[iy]) and grid[iy][ix]==AIR:
            if not solid_tiles or (ix,iy) not in solid_tiles:
                self.x=nx
        ix=int(self.x); iy=int(ny)
        if 0<=iy<rows and 0<=ix<len(grid[iy]) and grid[iy][ix]==AIR:
            if not solid_tiles or (ix,iy) not in solid_tiles:
                self.y=ny

    def has_item(self, iid): return iid in self.inventory
    def add_item(self, iid):
        if iid not in self.inventory:
            self.inventory.append(iid); return True
        return False

    def to_dict(self):
        return {'x':self.x,'y':self.y,'angle':self.angle,'pitch':self.pitch,
                'health':self.health,'sanity':self.sanity,'stamina':self.stamina,
                'flashlight':self.flashlight,'inventory':self.inventory,
                'notes':list(self.notes_collected),'puzzles':list(self.puzzles_solved)}

    @classmethod
    def from_dict(cls, d):
        p = cls(d['x'],d['y'],d.get('angle',0))
        p.pitch=d.get('pitch',0.0)
        p.health=d['health']; p.sanity=d['sanity']; p.stamina=d['stamina']
        p.flashlight=d['flashlight']; p.inventory=d['inventory']
        p.notes_collected=set(d.get('notes',[]))
        p.puzzles_solved=set(d.get('puzzles',[]))
        return p

# ========== ZONE ==========
class Zone:
    def __init__(self, name, raw):
        self.name=name
        self.grid, self.start, self.markers = parse_map(raw)
        self.items = {}
        self.doors_open=set()
        self.required_notes = []

    def place_items(self):
        for zn, iid, x, y in ITEM_PLACEMENTS:
            if zn==self.name:
                self.items[(x,y)] = iid
                if iid.startswith('note_'):
                    self.required_notes.append(iid)

    def open_door(self, x, y):
        if 0<=y<len(self.grid) and 0<=x<len(self.grid[0]):
            if self.grid[y][x]==DOOR:
                self.doors_open.add((x,y))
                self.grid[y][x]=AIR

    def to_dict(self):
        return {'doors':list(self.doors_open),
                'items':{f"{k[0]},{k[1]}":v for k,v in self.items.items()}}

    def from_dict(self, d):
        for k in d.get('doors',[]): self.open_door(k[0],k[1])
        self.items={}
        for ks,v in d.get('items',{}).items():
            x,y = map(int, ks.split(','))
            self.items[(x,y)] = v

# ========== ENTITY ==========
class Entity:
    """
    Enemy types:
      stalker  — slow, persistent hunter; chases relentlessly once alerted
      wraith   — fast, ignores walls (semi-phasing), quiet, hard to see
      watcher  — stands still, huge sight range, screams to alert others
      crawler  — very slow but silent; only detected when very close
      phantom  — teleports near player randomly, causes sanity drain
      brute    — very fast sprint, but needs line-of-sight; causes big HP damage
    """
    def __init__(self, kind, zone, x, y):
        self.kind = kind
        self.zone = zone
        self.x = float(x); self.y = float(y)
        self.start_x = float(x); self.start_y = float(y)
        self.angle = random.uniform(0, math.pi*2)
        self.state = 'patrol'
        self.hunt_t = 0.0
        self.stun_t = 0.0
        self.patrol_timer = 0.0
        self.patrol_target = None
        self.last_growl = 0.0
        self.last_jumpscare = 0.0
        self.teleport_timer = 0.0
        self.path = []
        self.path_timer = 0.0

        # Per-type stats
        if kind == 'stalker':
            self.speed=0.028; self.hear=10; self.see=7;  self.dmg=10; self.hp_dmg=8
            # Stalker-specific
            self.fear_speed   = self.speed * 2.6   # speed when player looks away
            self.base_speed   = self.speed
            self.detected_t   = 0.0                # time since first detection (for growl)
            self.step_timer   = 0.0                # footstep sound timer
            self.was_hunting  = False              # edge-detect for growl-on-detect
        elif kind == 'wraith':
            self.speed=0.040; self.hear=14; self.see=5;  self.dmg=14; self.hp_dmg=10
            self.phase=True   # can pass through walls partially
        elif kind == 'watcher':
            self.speed=0.010; self.hear=6;  self.see=14; self.dmg=6;  self.hp_dmg=5
        elif kind == 'crawler':
            self.speed=0.012; self.hear=3;  self.see=4;  self.dmg=8;  self.hp_dmg=12
            # Crawler is silent — only detected at very close range
        elif kind == 'phantom':
            self.speed=0.020; self.hear=8;  self.see=6;  self.dmg=18; self.hp_dmg=5
            self.teleport_timer = random.uniform(8,15)
        elif kind == 'brute':
            self.speed=0.055; self.hear=7;  self.see=9;  self.dmg=8;  self.hp_dmg=20
            self.sprint_speed=0.085
        elif kind == 'scissors':
            # The Scissors — medium-speed relentless hunter with a distinctive
            # skittering sound.  High sanity damage, moderate HP damage.
            # Slightly phasing (slips through doors) and has a wide hearing range.
            self.speed=0.038; self.hear=12; self.see=9;  self.dmg=16; self.hp_dmg=12
            self.phase=True          # can slip through open-door frames
            self.sprint_speed=0.062  # lunges when close
        else:
            self.speed=0.018; self.hear=6;  self.see=10; self.dmg=8;  self.hp_dmg=8

        if not hasattr(self,'phase'): self.phase=False
        if not hasattr(self,'sprint_speed'): self.sprint_speed=self.speed*1.6

        # Scissors uses pre-rendered 8-direction sprites; others use procedural art
        if kind == 'scissors':
            # Store None here; get_scissors_surf() is called per-frame in _draw()
            # so the correct directional frame is always picked.
            self.surf = None
        else:
            self.surf = gen_entity_sprite(kind)

    def dist(self, p): return math.hypot(self.x-p.x, self.y-p.y)

    def can_see(self, p, grid):
        d = self.dist(p)
        if d > self.see: return False
        # Crawler only sees if extremely close
        if self.kind == 'crawler' and d > 2.5: return False
        steps = max(2, int(d*4))
        for i in range(1, steps):
            t=i/steps
            cx=int(self.x+(p.x-self.x)*t); cy=int(self.y+(p.y-self.y)*t)
            if 0<=cy<len(grid) and 0<=cx<len(grid[cy]):
                if grid[cy][cx]!=AIR:
                    if self.phase: continue  # wraith phases through
                    return False
        return True

    def can_hear(self, p):
        d = self.dist(p)
        if self.kind == 'crawler': return d < 1.8  # crawler detects by proximity only
        return d < self.hear and p.noise > 25

    def _find_path(self, tx, ty, grid):
        """Simple BFS pathfinding."""
        sx, sy = int(self.x), int(self.y)
        gx, gy = int(tx), int(ty)
        if sx==gx and sy==gy: return []
        rows=len(grid); cols=len(grid[0]) if rows else 0
        q=collections.deque(); q.append((sx,sy)); came={( sx,sy):None}
        dirs=[(1,0),(-1,0),(0,1),(0,-1)]
        while q:
            cx,cy=q.popleft()
            if cx==gx and cy==gy:
                # reconstruct
                path=[]; n=(cx,cy)
                while n and n!=(sx,sy):
                    path.append(n); n=came[n]
                path.reverse()
                return path
            for ddx,ddy in dirs:
                nx2,ny2=cx+ddx,cy+ddy
                if (nx2,ny2) in came: continue
                if not(0<=ny2<rows and 0<=nx2<cols): continue
                if grid[ny2][nx2]!=AIR: continue
                came[(nx2,ny2)]=(cx,cy)
                q.append((nx2,ny2))
        return []

    def update(self, dt, p, grid, current_zone):
        if self.zone != current_zone: return
        if self.stun_t>0: self.stun_t-=dt; return

        sees  = self.can_see(p, grid)
        hears = self.can_hear(p)
        now   = time.time()

        # ── STALKER: full upgraded AI ──────────────────────────────────────────
        if self.kind == 'stalker':
            # ── Fear mechanic: is player facing AWAY from the stalker? ──
            # Angle from player to stalker
            angle_to_stalker = math.atan2(self.y - p.y, self.x - p.x)
            # Difference between player's facing and direction TO stalker
            # If |diff| > ~100°, player is looking away → stalker surges
            ang_diff = abs(((angle_to_stalker - p.angle + math.pi) % (math.pi * 2)) - math.pi)
            player_looking_away = ang_diff > math.radians(100)

            # ── State transitions ──
            if sees or hears:
                prev_state = self.state
                self.state = 'hunt'
                self.hunt_t = 10.0
                self.detected_t += dt
                # Growl on first detection (edge trigger)
                if not self.was_hunting:
                    if SFX: SFX.play('growl', 0.75)
                    self.last_growl = now
                    self.was_hunting = True
                # Periodic ambient growl while hunting
                elif now - self.last_growl > 5.0:
                    if SFX: SFX.play('growl', 0.4)
                    self.last_growl = now
                # Repath frequently during active sight
                if not self.path or self.path_timer <= 0:
                    self.path = self._find_path(p.x, p.y, grid)
                    self.path_timer = 0.35
            elif self.state == 'hunt':
                self.hunt_t -= dt
                self.path_timer -= dt
                if self.path_timer <= 0:
                    self.path = self._find_path(p.x, p.y, grid)
                    self.path_timer = 0.5
                if self.hunt_t <= 0:
                    self.state = 'patrol'
                    self.path = []
                    self.was_hunting = False
                    self.detected_t = 0.0
            else:
                self.was_hunting = False

            # ── Speed modulation ──
            d = self.dist(p)
            if self.state == 'hunt':
                if player_looking_away:
                    # Player turned back — surge forward silently but fast
                    effective_speed = self.fear_speed
                else:
                    # Player is watching — stalker creeps slowly
                    effective_speed = self.base_speed * 1.1
                # Slow down when very close (menacing stalk, not instant kill)
                if d < 2.5:
                    effective_speed *= 0.5
            else:
                effective_speed = self.base_speed

            # ── Footstep sounds ──
            if self.state == 'hunt':
                step_interval = 0.28 if player_looking_away else 0.55
                self.step_timer -= dt
                if self.step_timer <= 0:
                    self.step_timer = step_interval
                    vol = max(0.0, 0.6 - d * 0.055)  # quieter when far
                    if vol > 0.05 and SFX:
                        SFX.play('stomp', vol)

            # ── Movement ──
            if self.state == 'hunt':
                if self.path:
                    nt = self.path[0]
                    ntx, nty = nt[0] + 0.5, nt[1] + 0.5
                    if math.hypot(ntx - self.x, nty - self.y) < 0.4:
                        self.path.pop(0)
                    self._move_to(ntx, nty, dt * effective_speed, grid)
                else:
                    self._move_to(p.x, p.y, dt * effective_speed, grid)
            else:
                # Patrol
                self.patrol_timer -= dt
                if self.patrol_timer <= 0 or not self.patrol_target:
                    self.patrol_timer = random.uniform(3.0, 7.0)
                    rows = len(grid); cols = len(grid[0]) if rows else 0
                    for _ in range(20):
                        px2 = self.x + random.uniform(-7, 7)
                        py2 = self.y + random.uniform(-7, 7)
                        if 0 <= int(py2) < rows and 0 <= int(px2) < cols:
                            if grid[int(py2)][int(px2)] == AIR:
                                self.patrol_target = (px2, py2)
                                self.path = self._find_path(px2, py2, grid)
                                break
                if self.patrol_target:
                    if self.path:
                        nt = self.path[0]
                        ntx, nty = nt[0] + 0.5, nt[1] + 0.5
                        if math.hypot(ntx - self.x, nty - self.y) < 0.4:
                            self.path.pop(0)
                        self._move_to(ntx, nty, dt * self.base_speed, grid)
                    else:
                        self._move_to(self.patrol_target[0], self.patrol_target[1],
                                      dt * self.base_speed, grid)
                        if math.hypot(self.patrol_target[0] - self.x,
                                      self.patrol_target[1] - self.y) < 0.5:
                            self.patrol_target = None
            return   # stalker handled — skip generic block below

        # ── ALL OTHER ENEMY TYPES (unchanged logic) ────────────────────────────

        # --- Phantom: random teleport near player ---
        if self.kind == 'phantom':
            self.teleport_timer -= dt
            if self.teleport_timer <= 0 and self.state != 'hunt':
                self.teleport_timer = random.uniform(12, 20)
                # Teleport to random nearby open tile
                for _ in range(30):
                    ox = p.x + random.uniform(-5, 5)
                    oy = p.y + random.uniform(-5, 5)
                    if 0<=int(oy)<len(grid) and 0<=int(ox)<len(grid[0]):
                        if grid[int(oy)][int(ox)] == AIR and math.hypot(ox-p.x, oy-p.y) > 2:
                            self.x = ox; self.y = oy
                            if SFX: SFX.play('whisper', 0.6)
                            break

        # --- Watcher: alert nearby entities when it sees player ---
        if self.kind == 'watcher' and sees and self.state != 'hunt':
            if SFX:
                if now - self.last_growl > 3.0:
                    SFX.play('scream', 0.5)
                    self.last_growl = now

        # State transitions
        if sees or hears:
            self.state = 'hunt'; self.hunt_t = 8.0
            if now - self.last_growl > 4.0:
                if SFX: SFX.play('growl', 0.6)
                self.last_growl = now
            # Refresh path when entering hunt
            if not self.path or self.path_timer <= 0:
                self.path = self._find_path(p.x, p.y, grid)
                self.path_timer = 0.5
        elif self.state == 'hunt':
            self.hunt_t -= dt
            # Refresh path toward last known player pos
            self.path_timer -= dt
            if self.path_timer <= 0:
                self.path = self._find_path(p.x, p.y, grid)
                self.path_timer = 0.5
            if self.hunt_t <= 0:
                self.state = 'patrol'
                self.path = []

        # --- Movement ---
        if self.state == 'hunt':
            # Use BFS path if available
            if self.path:
                next_tile = self.path[0]
                ntx, nty = next_tile[0]+0.5, next_tile[1]+0.5
                if math.hypot(ntx-self.x, nty-self.y) < 0.4:
                    self.path.pop(0)
                spd = dt * (self.sprint_speed if self.kind=='brute' else self.speed*1.8)
                self._move_to(ntx, nty, spd, grid)
            else:
                # Direct chase if no path
                spd = dt * (self.sprint_speed if self.kind=='brute' else self.speed*1.8)
                self._move_to(p.x, p.y, spd, grid)
        else:
            # Patrol: move toward patrol_target or pick new one
            self.patrol_timer -= dt
            if self.patrol_timer <= 0 or not self.patrol_target:
                self.patrol_timer = random.uniform(2.5, 6.0)
                rows=len(grid); cols=len(grid[0]) if rows else 0
                for _ in range(20):
                    px2 = self.x + random.uniform(-6, 6)
                    py2 = self.y + random.uniform(-6, 6)
                    if 0<=int(py2)<rows and 0<=int(px2)<cols:
                        if grid[int(py2)][int(px2)] == AIR:
                            self.patrol_target = (px2, py2)
                            self.path = self._find_path(px2, py2, grid)
                            break

            if self.patrol_target:
                if self.path:
                    nt = self.path[0]
                    ntx, nty = nt[0]+0.5, nt[1]+0.5
                    if math.hypot(ntx-self.x, nty-self.y) < 0.4:
                        self.path.pop(0)
                    self._move_to(ntx, nty, dt*self.speed, grid)
                else:
                    self._move_to(self.patrol_target[0], self.patrol_target[1], dt*self.speed, grid)
                    if math.hypot(self.patrol_target[0]-self.x, self.patrol_target[1]-self.y) < 0.5:
                        self.patrol_target = None

    def _move_to(self, tx, ty, spd, grid):
        dx=tx-self.x; dy=ty-self.y
        d=math.hypot(dx,dy) or 1
        if d < 0.05: return
        nx=self.x+dx/d*spd; ny=self.y+dy/d*spd
        rows=len(grid)
        cols=len(grid[0]) if rows else 0
        # X movement
        if 0<=int(ny)<rows and 0<=int(nx)<cols:
            if grid[int(ny)][int(nx)]==AIR or self.phase:
                self.x=nx; self.y=ny
                self.angle=math.atan2(dy,dx)
                return
        # Slide X
        if 0<=int(self.y)<rows and 0<=int(nx)<cols and grid[int(self.y)][int(nx)]==AIR:
            self.x=nx
        # Slide Y
        if 0<=int(ny)<rows and 0<=int(self.x)<cols and grid[int(ny)][int(self.x)]==AIR:
            self.y=ny
        self.angle=math.atan2(dy,dx)

    def near(self, p, current_zone):
        return self.zone==current_zone and self.dist(p)<1.4

    def to_dict(self): return {'kind':self.kind,'zone':self.zone,'x':self.x,'y':self.y}
    def from_dict(self, d):
        self.kind=d['kind']; self.zone=d['zone']
        self.x=d['x']; self.y=d['y']

# ========== RENDERER ==========
class Renderer:
    def __init__(self, screen, fonts):
        self.screen=screen; self.fonts=fonts
        self.textures={}
        self._build_tex()
        self.zbuf=[0.0]*NUM_RAYS
        self._fl_val=1.0; self._fl_t=0.0
        self._col_cache={}

    def _build_tex(self):
        gens = {WALL:gen_wall_tex, DOOR:gen_door_tex, LOCKED_DOOR:gen_locked_door_tex,
                BOOKCASE:gen_bookcase_tex, MIRROR:gen_mirror_tex,
                PAINTING:gen_painting_tex, WINDOW:gen_window_tex, STAIR:gen_stair_tex}
        for tt, fn in gens.items():
            self.textures[tt] = [fn(c) for c in WALL_COLORS[tt]]

    def update_flashlight(self, dt, on, flicker, sanity):
        self._fl_t += dt
        if not on:
            self._fl_val = max(0.0, self._fl_val - dt*5)
            return
        wob = math.sin(self._fl_t*7)*0.025 + math.sin(self._fl_t*13)*0.012
        low = max(0,(50-sanity)/50)*0.10*math.sin(self._fl_t*30)
        target = max(0.05, min(1.0, 1.0 + wob + low - flicker*0.5))
        self._fl_val += (target-self._fl_val)*min(1.0, dt*6)

    def draw_floor_ceil(self, pitch=0):
        scr=self.screen
        horizon = HALF_H + int(pitch)
        pygame.draw.rect(scr, C_CEIL,  (0,0,WIDTH,horizon))
        pygame.draw.rect(scr, C_FLOOR, (0,horizon,WIDTH,HEIGHT-horizon))
        for i in range(60):
            t=i/60
            # Ceiling: darken toward horizon (bottom of ceiling area)
            c=tuple(int(C_CEIL[k]*(1-t*0.5)) for k in range(3))
            # Floor: darken toward horizon (top of floor area)
            c2=tuple(int(C_FLOOR[k]*(1-t*0.6)) for k in range(3))
            pygame.draw.line(scr,c,(0,horizon-60+i),(WIDTH,horizon-60+i))
            pygame.draw.line(scr,c2,(0,horizon+60-i),(WIDTH,horizon+60-i))

    def cast_rays(self, p, zone):
        grid=zone.grid; rows=len(grid)
        scr=self.screen; fl=self._fl_val; cache=self._col_cache
        pitch = int(getattr(p, 'pitch', 0))
        horizon = HALF_H + pitch
        angle = p.angle - HALF_FOV
        self.zbuf=[0.0]*NUM_RAYS
        for ray in range(NUM_RAYS):
            sa=math.sin(angle); ca=math.cos(angle)
            if ca==0: ca=1e-9
            if sa==0: sa=1e-9
            mx=int(p.x); my=int(p.y)
            ddx=abs(1/ca); ddy=abs(1/sa)
            sx=1 if ca>0 else -1; sy=1 if sa>0 else -1
            sdx=(mx+(1 if ca>0 else 0)-p.x)*ddx if ca>0 else (p.x-mx)*ddx
            sdy=(my+(1 if sa>0 else 0)-p.y)*ddy if sa>0 else (p.y-my)*ddy
            tile=WALL; side=0; hit=False
            for _ in range(MAX_DEPTH*2):
                if sdx<sdy: sdx+=ddx; mx+=sx; side=0
                else:       sdy+=ddy; my+=sy; side=1
                if mx<0 or my<0 or my>=rows or mx>=len(grid[my]): break
                if grid[my][mx]!=AIR: tile=grid[my][mx]; hit=True; break
            if side==0: depth=(mx-p.x+(0 if sx>0 else 1))/ca
            else:       depth=(my-p.y+(0 if sy>0 else 1))/sa
            depth=max(0.001, depth)
            self.zbuf[ray]=depth
            if not hit: angle+=DELTA_ANGLE; continue
            if side==0: wx=p.y+depth*sa
            else:       wx=p.x+depth*ca
            wx -= math.floor(wx)
            tx=int(wx*64)%64
            if (side==0 and ca>0) or (side==1 and sa<0): tx=63-tx
            ro=abs(angle-p.angle)
            while ro>math.pi: ro-=math.pi*2
            ro=abs(ro)
            cone=max(0,1-(ro/HALF_FOV)**1.8)
            atten=max(0,1-(depth/11.0)**1.6)
            sd=0.7 if side==1 else 1.0
            shade=min(1.0, 0.05 + fl*cone*atten*sd)
            sb=int(shade*30)*30
            ck=(tile,tx,sb)
            sc=cache.get(ck)
            if sc is None:
                tex=self.textures.get(tile, self.textures[WALL])
                t=tex[tx%len(tex)]
                col=pygame.Surface((1,64))
                m=sb/256.0
                for ty in range(64):
                    tc=t.get_at((tx%64,ty))
                    col.set_at((0,ty),(int(min(255,tc[0]*m)),int(min(255,tc[1]*m)),int(min(255,tc[2]*m))))
                sc=pygame.transform.scale(col,(SCALE,64))
                cache[ck]=sc
            wh=max(1, int(DIST/depth))
            wt=horizon-wh//2
            ct=max(0,wt); cb=min(HEIGHT,wt+wh); sh=cb-ct
            if sh>0:
                if wh!=64: drawn=pygame.transform.scale(sc,(SCALE,wh))
                else:      drawn=sc
                scr.blit(drawn,(ray*SCALE,ct),(0,ct-wt,SCALE,sh))
            angle+=DELTA_ANGLE
        if len(cache)>3000: self._col_cache={}

    def draw_sprites(self, p, sprites):
        if not sprites: return
        pitch = int(getattr(p, 'pitch', 0))
        sl=[(((s.x-p.x)**2+(s.y-p.y)**2), s) for s in sprites]
        sl.sort(key=lambda x:-x[0])
        for d2, sp in sl:
            dx=sp.x-p.x; dy=sp.y-p.y
            dist=math.sqrt(d2) or 0.001
            sa=math.atan2(dy,dx); ad=sa-p.angle
            while ad>math.pi: ad-=math.pi*2
            while ad<-math.pi: ad+=math.pi*2
            if abs(ad)>HALF_FOV+0.2: continue
            scx=int((ad/FOV+0.5)*WIDTH)
            base_h=max(1,int(DIST/dist))
            sh=max(2,int(base_h*sp.h_scale))
            floor_y = HALF_H + pitch + base_h//2
            if sp.surf is not None:
                sw_src,sh_src=sp.surf.get_size()
                aspect=sw_src/max(1,sh_src)
                sw=max(2,int(sh*aspect))
            elif sp.item_id:
                sw=max(4,int(sh*0.45))
            else:
                sw=max(4,int(sh*0.7))
            # For ceiling objects: pin the sprite TOP to the ceiling line.
            # For floor objects:   pin the sprite BOTTOM to the floor line.
            ceil_y = HALF_H + pitch - base_h // 2   # top of the wall slice = ceiling line
            is_ceiling = getattr(sp, 'ceiling', False)
            if is_ceiling:
                top = ceil_y
                bottom_y = top + sh
            else:
                bottom_y = floor_y - int(sp.y_off * sh)
                top = bottom_y - sh
            left=scx-sw//2
            cone=max(0,1-(abs(ad)/HALF_FOV)**2)
            da=max(0,1-(dist/10.0)**1.5)
            bright=max(0.05, self._fl_val*cone*da)

            if sp.surf is not None:
                src_w,src_h=sp.surf.get_size()
                for ci in range(sw):
                    sx=left+ci
                    if sx<0 or sx>=WIDTH: continue
                    ri=sx//SCALE
                    if not (0<=ri<NUM_RAYS and self.zbuf[ri]>dist): continue
                    txc=int(ci/sw*src_w); txc=max(0,min(src_w-1,txc))
                    cs=pygame.transform.scale(sp.surf.subsurface(pygame.Rect(txc,0,1,src_h)),(1,sh))
                    if bright<0.95:
                        ms=pygame.Surface((1,sh),pygame.SRCALPHA)
                        ba=int(bright*255); ms.fill((ba,ba,ba,255))
                        cs=cs.copy(); cs.blit(ms,(0,0),special_flags=pygame.BLEND_RGBA_MULT)
                    ct=max(0,top); cb=min(HEIGHT,top+sh)
                    if cb>ct:
                        self.screen.blit(cs,(sx,ct),pygame.Rect(0,ct-top,1,cb-ct))
            else:
                col=tuple(int(sp.color[i]*bright) for i in range(3))
                for sx in range(max(0,left),min(WIDTH,left+sw)):
                    ri=sx//SCALE
                    if 0<=ri<NUM_RAYS and self.zbuf[ri]>dist:
                        ct=max(0,top); cb=min(HEIGHT,top+sh)
                        if cb>ct: pygame.draw.line(self.screen,col,(sx,ct),(sx,cb-1))
            if dist<3.5 and sh>20:
                lbl_text = None
                if sp.item_id:
                    item = ITEMS.get(sp.item_id, {})
                    lbl_text = item.get('name', sp.item_id)
                elif sp.interact == 'cornerstone':
                    lbl_text = "[E] Read Cornerstone"
                elif sp.interact == 'puzzle':
                    lbl_text = "[E] Puzzle Panel"
                elif sp.interact == 'keystand':
                    lbl_text = "[E] Take Key"
                if lbl_text:
                    lbl=self.fonts['tiny'].render(lbl_text,True,C_AMBER)
                    self.screen.blit(lbl,(scx-lbl.get_width()//2,max(0,top-14)))

    def draw_flashlight_overlay(self):
        fl=self._fl_val; W,H=WIDTH,HEIGHT
        if fl<0.04:
            s=pygame.Surface((W,H)); s.fill((0,0,0)); s.set_alpha(235)
            self.screen.blit(s,(0,0)); return
        v=pygame.Surface((W,H),pygame.SRCALPHA)
        rx=max(20, int(W*(0.5-fl*0.22)))
        ry=max(20, int(H*(0.5-fl*0.20)))
        cx,cy=W//2,H//2
        max_a=int(200*(1.0-fl*0.35))
        for b in range(28):
            t=b/27
            rw=int(rx+(W//2-rx)*t); rh=int(ry+(H//2-ry)*t)
            a=int(t**1.4*max_a); a=max(0,min(220,a))
            pygame.draw.rect(v,(0,0,0,a),(cx-rw,cy-rh,rw*2,rh*2),2)
        sa=max_a
        pygame.draw.rect(v,(0,0,0,sa),(0,0,W,max(0,cy-ry)))
        pygame.draw.rect(v,(0,0,0,sa),(0,cy+ry,W,max(0,H-cy-ry)))
        pygame.draw.rect(v,(0,0,0,sa),(0,0,max(0,cx-rx),H))
        pygame.draw.rect(v,(0,0,0,sa),(cx+rx,0,max(0,W-cx-rx),H))
        self.screen.blit(v,(0,0))

# ========== HUD (with minimap always visible) ==========
class HUD:
    def __init__(self, screen, fonts):
        self.screen=screen; self.fonts=fonts
        self.msgs=[]; self.dialogue=[]
        self.interact_hint=None
        self.objective_text = ""
        self.flash_marker = None

        # ── Minimap fog-of-war ────────────────────────────────────────────────
        # explored_cells: maps zone_name → set of (tile_x, tile_y) the player
        # has passed through.  Only these cells are drawn on the minimap; the
        # rest stays dark so unexplored areas remain hidden.
        self.explored_cells: dict[str, set] = {}

        # hard_mode: when True the minimap is completely hidden.
        # Toggle via Game (see draw_minimap call).
        self.hard_mode: bool = False

    def push(self, msg, dur=4.0): self.msgs.append([msg,dur])
    def push_dialogue(self, spk, txt, dur=6.0): self.dialogue.append([spk,txt,dur])
    def banner(self, text, dur=3.5): self.flash_marker=[text, dur]

    def update(self, dt):
        self.msgs = [[m,d-dt] for m,d in self.msgs if d-dt>0]
        self.dialogue = [[s,t,d-dt] for s,t,d in self.dialogue if d-dt>0]
        if self.flash_marker:
            self.flash_marker[1]-=dt
            if self.flash_marker[1]<=0: self.flash_marker=None

    def _bar(self, x,y,w,h,val,col,bg,lbl):
        pygame.draw.rect(self.screen,bg,(x,y,w,h))
        pygame.draw.rect(self.screen,col,(x,y,int(w*val),h))
        pygame.draw.rect(self.screen,C_GREY,(x,y,w,h),1)
        l=self.fonts['tiny'].render(lbl,True,C_BONE)
        self.screen.blit(l,(x+2,y))

    def draw(self, p, zone_name, chapter_label):
        W,H=WIDTH,HEIGHT; fnt=self.fonts; scr=self.screen
        bw=180
        self._bar(8,H-70,bw,12,p.health/100,(180,20,20),(60,10,10),"HP")
        self._bar(8,H-52,bw,12,p.sanity/100,(80,20,120) if p.sanity<30 else (60,100,180),(20,8,40),"SN")
        self._bar(8,H-34,bw,12,p.stamina/100,(30,140,70),(8,40,18),"ST")
        self._bar(8,H-16,bw,12,p.noise/100,(200,160,20) if p.noise>50 else (100,80,10),(40,30,5),"NZ")
        cx,cy=W//2,H//2
        cc=C_RED if self.interact_hint else C_BONE
        pygame.draw.line(scr,cc,(cx-8,cy),(cx+8,cy),1)
        pygame.draw.line(scr,cc,(cx,cy-8),(cx,cy+8),1)
        pygame.draw.circle(scr,cc,(cx,cy),3,1)
        zl=fnt['small'].render(f"{ZONE_NAMES.get(zone_name,'?')}  —  {chapter_label}",True,C_SEPIA)
        scr.blit(zl,(W-zl.get_width()-10,8))
        nl=fnt['small'].render(f"NOTES: {len(p.notes_collected)}/11",True,C_PURPLE)
        scr.blit(nl,(W-nl.get_width()-10,28))
        fc=C_AMBER if p.flashlight else C_GREY
        scr.blit(fnt['small'].render("[F] LIGHT",True,fc),(8,8))
        if self.objective_text:
            ob = fnt['small'].render("OBJECTIVE: "+self.objective_text, True, C_GOLD)
            bg = pygame.Surface((ob.get_width()+20, ob.get_height()+8), pygame.SRCALPHA)
            bg.fill((0,0,0,160))
            scr.blit(bg, (W//2-ob.get_width()//2-10, 6))
            scr.blit(ob, (W//2-ob.get_width()//2, 10))
        if self.interact_hint:
            h=fnt['med'].render(f"[E] {self.interact_hint}",True,C_AMBER)
            scr.blit(h,(W//2-h.get_width()//2,H-130))
        for i,(m,t) in enumerate(reversed(self.msgs[-3:])):
            a=min(255,int(t*120))
            sf=fnt['small'].render(m,True,C_BONE); sf.set_alpha(a)
            scr.blit(sf,(W//2-sf.get_width()//2,H//2+60+i*20))
        if self.dialogue:
            spk,txt,t = self.dialogue[0]
            a=min(255,int(min(1.0,t)*255))
            bw_=W-200; bh=100
            bs=pygame.Surface((bw_,bh),pygame.SRCALPHA); bs.fill((0,0,0,180))
            scr.blit(bs,(100,H-160))
            sl=fnt['med'].render(spk,True,C_RED); sl.set_alpha(a)
            scr.blit(sl,(120,H-155))
            for li,line in enumerate(txt.split('\n')):
                tl=fnt['small'].render(line,True,C_BONE); tl.set_alpha(a)
                scr.blit(tl,(120,H-130+li*18))
        if self.flash_marker:
            text, t = self.flash_marker
            a = min(255, int(t*180))
            big = fnt['large'].render(text, True, C_GOLD)
            bg = pygame.Surface((big.get_width()+40, big.get_height()+20), pygame.SRCALPHA)
            bg.fill((0,0,0,200))
            scr.blit(bg, (W//2-big.get_width()//2-20, H//3))
            big.set_alpha(a)
            scr.blit(big, (W//2-big.get_width()//2, H//3+10))
        if p.sanity<70:
            va=int((70-p.sanity)/70*120)
            for th in range(0,40,5):
                a=max(0,va-th*3)
                vs=pygame.Surface((W,H),pygame.SRCALPHA)
                pygame.draw.rect(vs,(60,0,80,a),(th,th,W-th*2,H-th*2),5)
                scr.blit(vs,(0,0))

    # ── Minimap helpers ───────────────────────────────────────────────────────

    # Exploration radius: tiles within this Chebyshev distance of the player
    # are revealed when update_exploration() is called each frame.
    EXPLORE_RADIUS = 3

    def update_exploration(self, zone_name: str, px: float, py: float) -> None:
        """Mark tiles near the player as explored for fog-of-war.

        Call once per game frame (before draw_minimap) so that newly visited
        cells are revealed in real time.

        Args:
            zone_name: Key of the current zone (e.g. 'ground').
            px, py:    Player world-space position (float tile coords).
        """
        if self.hard_mode:
            return  # Map disabled — don't bother tracking

        explored = self.explored_cells.setdefault(zone_name, set())
        tx, ty = int(px), int(py)
        r = self.EXPLORE_RADIUS
        for dy in range(-r, r + 1):
            for dx in range(-r, r + 1):
                explored.add((tx + dx, ty + dy))

    # ── Minimap rendering ─────────────────────────────────────────────────────

    # MINIMAP (always visible in gameplay unless hard_mode is enabled)
    def draw_minimap(self, p, zone, entities, current_zone, solid_set=None):
        """Draw the minimap with fog-of-war.

        Unexplored tiles are rendered as near-black fog.  Only cells that the
        player has walked near (tracked by update_exploration) are revealed.
        In hard_mode the entire minimap is suppressed.

        All original colour conventions, layout constants, entity dots and
        player arrow are preserved exactly.
        """
        # ── Hard-mode gate ────────────────────────────────────────────────────
        if self.hard_mode:
            # Show a small "MAP DISABLED" label so the player knows it's intentional
            lbl = self.fonts['tiny'].render("[ MAP DISABLED ]", True, (80, 30, 30))
            self.screen.blit(lbl, (WIDTH - lbl.get_width() - 10, HEIGHT - 20))
            return

        # ── Layout constants (unchanged from original) ────────────────────────
        MM = 200; PAD = 10; R = 8
        CELL = MM // (R * 2 + 1)
        ox = WIDTH - MM - PAD; oy = HEIGHT - MM - PAD

        # ── Background panel ──────────────────────────────────────────────────
        bg = pygame.Surface((MM, MM), pygame.SRCALPHA)
        bg.fill((4, 3, 6, 185))
        self.screen.blit(bg, (ox, oy))
        pygame.draw.rect(self.screen, (55, 45, 35), (ox, oy, MM, MM), 1)

        # ── Tile colours (unchanged palette) ─────────────────────────────────
        grid = zone.grid; rows = len(grid)
        ptx = int(p.x); pty = int(p.y)

        # Fetch the set of explored cells for this zone
        explored = self.explored_cells.get(current_zone, set())

        # FOG_DARK: colour drawn for tiles the player has never been near.
        # Uses a nearly-black tone with a faint blue tint so it reads as
        # "unknown" without being the same as a solid wall.
        FOG_DARK = (6, 6, 14)

        for dy in range(-R, R + 1):
            for dx in range(-R, R + 1):
                tx = ptx + dx; ty = pty + dy
                sx = ox + (dx + R) * CELL; sy = oy + (dy + R) * CELL

                # Out-of-bounds → void
                if ty < 0 or tx < 0 or ty >= rows or tx >= len(grid[ty]):
                    pygame.draw.rect(self.screen, (4, 4, 8), (sx, sy, CELL, CELL))
                    continue

                # ── Fog of war ────────────────────────────────────────────────
                if (tx, ty) not in explored:
                    # Unexplored: draw solid fog tile
                    pygame.draw.rect(self.screen, FOG_DARK, (sx, sy, CELL, CELL))
                    continue

                # ── Revealed tile: original colour logic (unchanged) ──────────
                t = grid[ty][tx]
                if   t == AIR:         c = (32, 26, 20)
                elif t == DOOR:        c = (160, 100, 30)
                elif t == LOCKED_DOOR: c = (180, 30, 30)
                elif t == WINDOW:      c = (40, 70, 110)
                elif t == MIRROR:      c = (100, 130, 160)
                elif t == BOOKCASE:    c = (90, 50, 20)
                elif t == PAINTING:    c = (140, 80, 30)
                else:                  c = (68, 58, 46)
                pygame.draw.rect(self.screen, c, (sx, sy, CELL, CELL))

        # ── Items (only if tile is explored) ─────────────────────────────────
        for (ix, iy) in zone.items.keys():
            if (ix, iy) not in explored:
                continue
            ddx = ix - ptx; ddy = iy - pty
            if abs(ddx) <= R and abs(ddy) <= R:
                sx = ox + (ddx + R) * CELL + CELL // 2
                sy = oy + (ddy + R) * CELL + CELL // 2
                pygame.draw.circle(self.screen, C_GREEN, (sx, sy), max(2, CELL // 3))

        # ── Entities (unchanged — always visible when in range) ───────────────
        for e in entities:
            if e.zone == current_zone:
                ddx = int(e.x) - ptx; ddy = int(e.y) - pty
                if abs(ddx) <= R and abs(ddy) <= R:
                    sx = ox + (ddx + R) * CELL + CELL // 2
                    sy = oy + (ddy + R) * CELL + CELL // 2
                    mc = C_RED if e.state == 'hunt' else C_DRED
                    pygame.draw.circle(self.screen, mc, (sx, sy), max(3, CELL // 2))

        # ── Player marker + direction arrow (unchanged) ───────────────────────
        ccx = ox + R * CELL + CELL // 2; ccy = oy + R * CELL + CELL // 2
        pygame.draw.circle(self.screen, C_AMBER, (ccx, ccy), 3)
        ax = int(ccx + math.cos(p.angle) * CELL * 1.5)
        ay = int(ccy + math.sin(p.angle) * CELL * 1.5)
        pygame.draw.line(self.screen, C_AMBER, (ccx, ccy), (ax, ay), 2)

        # ── Zone label (unchanged) ────────────────────────────────────────────
        lbl = self.fonts['tiny'].render(
            ZONE_NAMES.get(current_zone, current_zone), True, (120, 100, 70))
        self.screen.blit(lbl, (ox + MM - lbl.get_width() - 3, oy + MM - 13))

# ========== SCREENS (full map on M) ==========
class Screens:
    def __init__(self, screen, fonts):
        self.screen=screen; self.fonts=fonts

    def title(self):
        scr=self.screen; fnt=self.fonts; W,H=WIDTH,HEIGHT
        scr.fill(C_BLACK)
        for _ in range(20):
            a=random.randint(5,20)
            s=pygame.Surface((W,H),pygame.SRCALPHA)
            pygame.draw.line(s,(80,0,0,a),(random.randint(0,W),0),(random.randint(0,W),H))
            scr.blit(s,(0,0))
        t=fnt['title'].render("MANSION OF LOST MEMORY",True,C_RED)
        sub=fnt['large'].render("A Horror Experience",True,C_SEPIA)
        story=fnt['small'].render('"Don\'t trust the house. Don\'t trust me either."',True,C_BONE)
        i=fnt['med'].render("ENTER — New Game     L — Load Save     ESC — Quit",True,C_GREY)
        scr.blit(t,(W//2-t.get_width()//2,H//4))
        scr.blit(sub,(W//2-sub.get_width()//2,H//4+70))
        scr.blit(story,(W//2-story.get_width()//2,H//2))
        scr.blit(i,(W//2-i.get_width()//2,H*3//4))
        ctrl=["WASD = Move    Mouse X = Turn    Mouse Y = Look Up/Down    F = Flashlight    Shift = Sprint    Ctrl = Crouch",
              "E = Interact    TAB = Inventory    M = Full Map    J = Journal    O = Objectives",
              "Q/Z = Look Up/Down (keyboard)    F5 = Save    F9 = Load    H = Toggle Map (Hard Mode)    ESC = Pause"]
        for li,ln in enumerate(ctrl):
            s=fnt['tiny'].render(ln,True,C_DGREY)
            scr.blit(s,(W//2-s.get_width()//2,H-90+li*18))

    def chapter(self, idx):
        scr=self.screen; fnt=self.fonts; W,H=WIDTH,HEIGHT
        scr.fill(C_BLACK)
        if idx>=len(CHAPTER_INTROS): return
        roman,title,body=CHAPTER_INTROS[idx]
        r=fnt['large'].render(roman,True,C_DRED)
        t=fnt['large'].render(title,True,C_SEPIA)
        scr.blit(r,(W//2-r.get_width()//2,H//5))
        scr.blit(t,(W//2-t.get_width()//2,H//5+50))
        pygame.draw.line(scr,C_DRED,(W//4,H//5+90),(3*W//4,H//5+90),1)
        for li,line in enumerate(body.split('\n')):
            s=fnt['small'].render(line,True,C_BONE)
            scr.blit(s,(W//2-s.get_width()//2,H//3+li*22))
        c=fnt['tiny'].render("Press ENTER to begin...",True,C_GREY)
        scr.blit(c,(W//2-c.get_width()//2,H-60))

    def inventory(self, p):
        scr=self.screen; fnt=self.fonts; W,H=WIDTH,HEIGHT
        ov=pygame.Surface((W,H),pygame.SRCALPHA); ov.fill((0,0,0,210))
        scr.blit(ov,(0,0))
        t=fnt['large'].render("INVENTORY",True,C_SEPIA)
        scr.blit(t,(W//2-t.get_width()//2,30))
        cols=3; iw=240; ih=80
        sx=W//2-(cols*(iw+10))//2
        for idx,iid in enumerate(p.inventory):
            it=ITEMS.get(iid,{'name':iid,'desc':'','icon':'?'})
            col=idx%cols; row=idx//cols
            ix=sx+col*(iw+10); iy=90+row*(ih+10)
            pygame.draw.rect(scr,C_DGREY,(ix,iy,iw,ih))
            pygame.draw.rect(scr,C_GREY,(ix,iy,iw,ih),1)
            ic=fnt['large'].render(it['icon'],True,C_AMBER)
            scr.blit(ic,(ix+10,iy+10))
            nm=fnt['small'].render(it['name'],True,C_BONE)
            scr.blit(nm,(ix+50,iy+8))
            for li,ln in enumerate(it['desc'].split('\n')[:3]):
                d=fnt['tiny'].render(ln[:38],True,C_GREY)
                scr.blit(d,(ix+50,iy+28+li*14))
        h=fnt['tiny'].render("TAB to close",True,C_GREY)
        scr.blit(h,(W//2-h.get_width()//2,H-30))

    def journal(self, p):
        scr=self.screen; fnt=self.fonts; W,H=WIDTH,HEIGHT
        ov=pygame.Surface((W,H),pygame.SRCALPHA); ov.fill((8,5,3,220))
        scr.blit(ov,(0,0))
        t=fnt['large'].render("JOURNAL — MEMORY NOTES",True,C_SEPIA)
        scr.blit(t,(W//2-t.get_width()//2,20))
        pygame.draw.line(scr,C_DRED,(60,58),(W-60,58),1)
        notes=[i for i in p.inventory if i.startswith('note_')]
        if not notes:
            m=fnt['med'].render("No notes found yet.",True,C_GREY)
            scr.blit(m,(W//2-m.get_width()//2,H//2))
        else:
            cw=W//2-60
            for ni,nid in enumerate(notes[:8]):
                it=ITEMS.get(nid,{})
                col=ni%2; row=ni//2
                nx=60+col*(cw+20); ny=70+row*135
                pygame.draw.rect(scr,C_DGREY,(nx,ny,cw,120))
                pygame.draw.rect(scr,C_SEPIA,(nx,ny,cw,120),1)
                nm=fnt['small'].render(it.get('name','?'),True,C_AMBER)
                scr.blit(nm,(nx+10,ny+8))
                for li,ln in enumerate(it.get('desc','').split('\n')[:5]):
                    d=fnt['tiny'].render(ln[:60],True,C_BONE)
                    scr.blit(d,(nx+10,ny+30+li*16))
        h=fnt['tiny'].render("J to close",True,C_GREY)
        scr.blit(h,(W//2-h.get_width()//2,H-30))

    def objectives(self, p, current_zone, chapter):
        scr=self.screen; fnt=self.fonts; W,H=WIDTH,HEIGHT
        ov=pygame.Surface((W,H),pygame.SRCALPHA); ov.fill((0,0,0,220))
        scr.blit(ov,(0,0))
        t=fnt['large'].render("OBJECTIVES",True,C_GOLD)
        scr.blit(t,(W//2-t.get_width()//2,30))
        pygame.draw.line(scr,C_GOLD,(W//4,75),(3*W//4,75),1)

        items=[
            (chapter>=1, "I. GROUND FLOOR — Find 4 notes, read the cornerstone, solve the panel"),
            (chapter>=1, f"   • Notes collected: {sum(1 for n in p.notes_collected if n.startswith('note_g'))}/4"),
            (chapter>=1, f"   • Cornerstone code: {'1887' if 'note_g3' in p.notes_collected else '????'}"),
            (chapter>=1, f"   • Stairwell Key obtained: {'YES' if 'key_second' in p.inventory else 'NO'}"),
            (chapter>=2, "II. SECOND FLOOR — Find 4 notes, use diary date, solve panel"),
            (chapter>=2, f"   • Notes collected: {sum(1 for n in p.notes_collected if n.startswith('note_s'))}/4"),
            (chapter>=2, f"   • Attic Key obtained: {'YES' if 'key_third' in p.inventory else 'NO'}"),
            (chapter>=3, "III. ATTIC — Find 3 notes + medallion, solve final panel"),
            (chapter>=3, f"   • Notes collected: {sum(1 for n in p.notes_collected if n.startswith('note_t'))}/3"),
            (chapter>=3, f"   • Front Door Key: {'YES' if 'key_exit' in p.inventory else 'NO'}"),
            (chapter>=4, "IV. ESCAPE — Reach the gate in the garden"),
        ]
        y=110
        for shown, line in items:
            col = C_BONE if shown else C_DGREY
            ln=fnt['small'].render(line,True,col)
            scr.blit(ln,(80,y)); y+=24
        h=fnt['tiny'].render("O to close",True,C_GREY)
        scr.blit(h,(W//2-h.get_width()//2,H-30))

    def pause(self):
        scr=self.screen; fnt=self.fonts; W,H=WIDTH,HEIGHT
        ov=pygame.Surface((W,H),pygame.SRCALPHA); ov.fill((0,0,0,170))
        scr.blit(ov,(0,0))
        p=fnt['title'].render("PAUSED",True,C_SEPIA)
        scr.blit(p,(W//2-p.get_width()//2,H//3))
        for i,ln in enumerate(["ENTER — Resume","F5 — Save","F9 — Load","ESC — Quit to Menu"]):
            s=fnt['med'].render(ln,True,C_BONE)
            scr.blit(s,(W//2-s.get_width()//2,H//2+i*36))

    def death(self):
        scr=self.screen; fnt=self.fonts; W,H=WIDTH,HEIGHT
        scr.fill(C_BLACK)
        d=fnt['title'].render("YOU ARE PART OF IT NOW",True,C_DRED)
        s=fnt['med'].render("The house has swallowed you.",True,C_GREY)
        r=fnt['small'].render("Press ENTER to try again...",True,C_DGREY)
        scr.blit(d,(W//2-d.get_width()//2,H//3))
        scr.blit(s,(W//2-s.get_width()//2,H//2))
        scr.blit(r,(W//2-r.get_width()//2,H*2//3))

    def ending(self, good):
        scr=self.screen; fnt=self.fonts; W,H=WIDTH,HEIGHT
        scr.fill(C_BLACK)
        if good:
            t=fnt['title'].render("YOU LEFT",True,C_BONE)
            s1=fnt['med'].render("The house stands empty again.",True,C_GREY)
            s2=fnt['small'].render("Or so you tell yourself.",True,C_SEPIA)
        else:
            t=fnt['title'].render("YOU STAYED",True,C_DRED)
            s1=fnt['med'].render("The memories are complete now.",True,C_GREY)
            s2=fnt['small'].render("You built this. You are this.",True,C_SEPIA)
        scr.blit(t,(W//2-t.get_width()//2,H//4))
        scr.blit(s1,(W//2-s1.get_width()//2,H//2-20))
        scr.blit(s2,(W//2-s2.get_width()//2,H//2+20))
        r=fnt['small'].render("Press ENTER for main menu",True,C_DGREY)
        scr.blit(r,(W//2-r.get_width()//2,H*3//4))

    def puzzle(self, pid, entered):
        scr=self.screen; fnt=self.fonts; W,H=WIDTH,HEIGHT
        ov=pygame.Surface((W,H),pygame.SRCALPHA); ov.fill((0,0,0,220))
        scr.blit(ov,(0,0))
        puz=PUZZLES.get(pid,{})
        t=fnt['large'].render("PUZZLE PANEL",True,C_SEPIA)
        scr.blit(t,(W//2-t.get_width()//2,H//4))
        pygame.draw.line(scr,C_GOLD,(W//4,H//4+40),(3*W//4,H//4+40),1)
        h=fnt['med'].render("Hint:",True,C_GOLD)
        scr.blit(h,(W//2-h.get_width()//2,H//4+60))
        for li, ln in enumerate(puz.get('hint','').split('\n')):
            hm=fnt['small'].render(ln,True,C_BONE)
            scr.blit(hm,(W//2-hm.get_width()//2,H//4+90+li*20))
        cd=fnt['title'].render(entered+'_'*(4-len(entered)),True,C_AMBER)
        scr.blit(cd,(W//2-cd.get_width()//2,H//2+40))
        i=fnt['tiny'].render("Type 4 digits — ENTER to confirm — ESC to leave",True,C_GREY)
        scr.blit(i,(W//2-i.get_width()//2,H*3//4))

    def cornerstone(self, zone='ground'):
        scr=self.screen; fnt=self.fonts; W,H=WIDTH,HEIGHT
        ov=pygame.Surface((W,H),pygame.SRCALPHA); ov.fill((0,0,0,230))
        scr.blit(ov,(0,0))
        if zone=='second':
            t=fnt['large'].render("ELARA'S MEMORIAL STONE",True,C_SEPIA)
            scr.blit(t,(W//2-t.get_width()//2,H//3))
            body=["Carved into the stone above the fireplace:",
                  "  'To Elara — MARCH FOURTEENTH — never forgotten.'",
                  "  Beneath: 'The date is the key. Write it as four digits.'",
                  "  (Day then month: 14th of March = 1 4 0 3 = 1403? No —",
                  "   day-and-month as written: MARCH 14 = 0 3 1 4 = 0314)"]
        else:
            t=fnt['large'].render("THE FOUNDATION CORNERSTONE",True,C_SEPIA)
            scr.blit(t,(W//2-t.get_width()//2,H//3))
            body=["This house, the VOSS estate,","was built in the year 1887.",
                  "The family motto reads: 'Memory is a room you cannot leave.'"]
        for li,ln in enumerate(body):
            s=fnt['small'].render(ln,True,C_BONE)
            scr.blit(s,(W//2-s.get_width()//2,H//2+li*26))
        h=fnt['tiny'].render("Press any key to continue...",True,C_GREY)
        scr.blit(h,(W//2-h.get_width()//2,H*3//4+40))

    def full_map(self, zone, player, entities, current_zone):
        scr=self.screen; fnt=self.fonts; W,H=WIDTH,HEIGHT
        overlay=pygame.Surface((W,H),pygame.SRCALPHA)
        overlay.fill((0,0,0,230))
        scr.blit(overlay,(0,0))
        title = fnt['large'].render(f"FULL MAP — {ZONE_NAMES.get(current_zone, current_zone)}", True, C_GOLD)
        scr.blit(title, (W//2 - title.get_width()//2, 20))
        grid = zone.grid
        rows, cols = len(grid), len(grid[0])
        margin = 60
        map_w = W - 2*margin
        map_h = H - 2*margin - 80
        cell_w = map_w // cols
        cell_h = map_h // rows
        cell_size = min(cell_w, cell_h, 20)
        offset_x = margin + (map_w - cols*cell_size)//2
        offset_y = margin + 40 + (map_h - rows*cell_size)//2
        for y in range(rows):
            for x in range(cols):
                rect = pygame.Rect(offset_x + x*cell_size, offset_y + y*cell_size, cell_size, cell_size)
                tile = grid[y][x]
                if tile == AIR: color=(25,20,16)
                elif tile == WALL: color=(60,50,40)
                elif tile == DOOR: color=(150,95,35)
                elif tile == LOCKED_DOOR: color=(160,40,30)
                elif tile == WINDOW: color=(55,80,120)
                elif tile == MIRROR: color=(130,160,190)
                elif tile == BOOKCASE: color=(90,55,30)
                elif tile == PAINTING: color=(140,90,45)
                elif tile == STAIR: color=(170,130,60)
                else: color=(80,80,90)
                pygame.draw.rect(scr, color, rect)
                pygame.draw.rect(scr, (40,35,30), rect, 1)
        for (ix,iy) in zone.items.keys():
            rect = pygame.Rect(offset_x + ix*cell_size, offset_y + iy*cell_size, cell_size, cell_size)
            pygame.draw.circle(scr, C_GREEN, rect.center, cell_size//4)
        px, py = player.x, player.y
        prect = pygame.Rect(offset_x + int(px)*cell_size, offset_y + int(py)*cell_size, cell_size, cell_size)
        pygame.draw.circle(scr, C_AMBER, prect.center, cell_size//2)
        angle = player.angle
        end_x = prect.centerx + int(math.cos(angle)*cell_size*0.7)
        end_y = prect.centery + int(math.sin(angle)*cell_size*0.7)
        pygame.draw.line(scr, C_AMBER, prect.center, (end_x, end_y), 3)
        for ent in entities:
            if ent.zone == current_zone:
                er = pygame.Rect(offset_x + int(ent.x)*cell_size, offset_y + int(ent.y)*cell_size, cell_size, cell_size)
                pygame.draw.circle(scr, C_RED, er.center, cell_size//3)
        legend_y = H - 50
        legend_items = [("You", C_AMBER), ("Enemy", C_RED), ("Item", C_GREEN)]
        leg_x = margin
        for leg_text, leg_col in legend_items:
            pygame.draw.rect(scr, leg_col, (leg_x, legend_y, 15, 15))
            label = fnt['tiny'].render(leg_text, True, C_BONE)
            scr.blit(label, (leg_x+20, legend_y))
            leg_x += 100
        hint = fnt['tiny'].render("Press M or ESC to close", True, C_GREY)
        scr.blit(hint, (W - hint.get_width() - 20, H - 30))

# ========== GAME CLASS ==========

# ========== ZONE CLASS ==========
class Zone:
    def __init__(self, name, raw):
        self.name = name
        self.grid, self.start, self.markers = parse_map(raw)
        self.items = {}
        self.doors_open = set()

    def place_items(self):
        for zone, iid, ix, iy in ITEM_PLACEMENTS:
            if zone == self.name:
                self.items[(ix, iy)] = iid

    def open_door(self, x, y):
        if 0 <= y < len(self.grid) and 0 <= x < len(self.grid[y]):
            if self.grid[y][x] in (DOOR, LOCKED_DOOR):
                self.grid[y][x] = AIR
                self.doors_open.add((x, y))

    def to_dict(self):
        return {
            'items': {str(k): v for k, v in self.items.items()},
            'doors_open': list(self.doors_open),
        }

    def from_dict(self, d):
        import ast
        self.items = {}
        for ks, v in d.get('items', {}).items():
            self.items[ast.literal_eval(ks)] = v
        for k in d.get('doors_open', []):
            self.open_door(k[0], k[1])


# ========== PLAYER ==========
class Player:
    def __init__(self, x, y, angle=0.0):
        self.x = float(x); self.y = float(y); self.angle = float(angle)
        self.pitch = 0.0
        self.health = 100.0; self.sanity = 100.0
        self.stamina = 100.0; self.noise = 0.0
        self.flashlight = 1
        self.inventory = ['flashlight']
        self.notes_collected = set()
        self.puzzles_solved = set()
        self.step_timer = 0.0

    def has_item(self, iid): return iid in self.inventory

    def add_item(self, iid):
        if iid not in self.inventory:
            self.inventory.append(iid)

    def use_consumable(self):
        """Use first consumable in inventory. Returns message or None."""
        for it in ['remedy', 'bandage']:
            if it in self.inventory:
                self.inventory.remove(it)
                if it == 'remedy':
                    self.sanity = min(100, self.sanity + 35)
                    return "You drink the calming remedy. Your mind steadies."
                else:
                    self.health = min(100, self.health + 25)
                    return "You wrap the old bandage around the wound."
        return None

    def move(self, grid, dx, dy, furn_solid=None):
        rows = len(grid)
        nx = self.x + dx; ny = self.y + dy
        iy = int(self.y); inx = int(nx)
        solid = furn_solid or set()
        if 0 <= iy < rows and 0 <= inx < len(grid[iy]):
            if grid[iy][inx] == AIR and (inx, iy) not in solid:
                self.x = nx
        ix = int(self.x); iny = int(ny)
        if 0 <= iny < rows and 0 <= ix < len(grid[iny]):
            if grid[iny][ix] == AIR and (ix, iny) not in solid:
                self.y = ny

    def to_dict(self):
        return {'x': self.x, 'y': self.y, 'angle': self.angle,
                'health': self.health, 'sanity': self.sanity,
                'stamina': self.stamina, 'flashlight': self.flashlight,
                'inventory': self.inventory,
                'notes_collected': list(self.notes_collected),
                'puzzles_solved': list(self.puzzles_solved)}

    @classmethod
    def from_dict(cls, d):
        p = cls(d['x'], d['y'], d.get('angle', 0.0))
        p.health = d.get('health', 100); p.sanity = d.get('sanity', 100)
        p.stamina = d.get('stamina', 100); p.flashlight = d.get('flashlight', 1)
        p.inventory = d.get('inventory', ['flashlight'])
        p.notes_collected = set(d.get('notes_collected', []))
        p.puzzles_solved = set(d.get('puzzles_solved', []))
        return p


# ========== SPRITE WRAPPERS ==========
class Sprite:
    def __init__(self, x, y, color, label, item_id=None):
        self.x = float(x) + 0.5; self.y = float(y) + 0.5
        self.color = color; self.label = label; self.item_id = item_id
        self.surf = None; self.h_scale = 1.0; self.y_off = 0.0
        self.solid = False; self.kind = 'item'
        self.interact = None

class FurnitureSprite(Sprite):
    def __init__(self, x, y, surf, interact_tag='', h_scale=1.0, y_off=0.0, solid=False, interact=None, ceiling=False):
        super().__init__(int(x), int(y), (0,0,0), interact_tag)
        self.surf = surf; self.h_scale = h_scale; self.y_off = y_off
        self.solid = solid; self.kind = 'furn'; self.interact = interact
        self.item_id = None; self.ceiling = ceiling


# ========== GAME CLASS ==========
class Game:
    ST_TITLE='title'; ST_CHAPTER='chapter'; ST_PLAY='play'; ST_PAUSE='pause'
    ST_INV='inv'; ST_JOURNAL='journal'; ST_OBJ='obj'; ST_PUZZLE='puzzle'
    ST_DEATH='death'; ST_END='end'; ST_CORNERSTONE='cs'; ST_FULLMAP='fullmap'
    ST_CUTSCENE='cutscene'

    def __init__(self):
        global SFX
        pygame.init()
        pygame.display.set_caption("Mansion of Lost Memory")
        self.screen = pygame.display.set_mode((WIDTH, HEIGHT))
        self.clock = pygame.time.Clock()
        pygame.mouse.set_visible(True); pygame.event.set_grab(False)
        pygame.mouse.get_rel()

        # Pre-load scissors sprites now that pygame display is initialised
        _load_scissors_frames()

        SFX = SoundBank()

        def lf(sz):
            for name in ('georgia', 'freesansbold.ttf', None):
                try:
                    return (pygame.font.Font(name, sz) if name and '.' in name
                            else pygame.font.SysFont(name, sz, bold=True) if name
                            else pygame.font.Font(None, sz))
                except: pass
            return pygame.font.Font(None, sz)

        self.fonts = {
            'title': lf(52), 'large': lf(32),
            'med': lf(22), 'small': lf(16), 'tiny': lf(13)
        }

        # Zones
        self.zones = {zn: Zone(zn, r) for zn, r in ZONE_RAW.items()}
        for z in self.zones.values():
            z.place_items()

        # Entities — defined per chapter so we can add/remove
        self.entities = self._make_entities(0)

        self.renderer = Renderer(self.screen, self.fonts)
        self.hud = HUD(self.screen, self.fonts)
        self.screens = Screens(self.screen, self.fonts)

        self.current_zone = 'ground'
        self.chapter = 0
        self.player = Player(*self.zones['ground'].start)

        # State machine
        self.state = self.ST_TITLE
        self.active_puzzle = None
        self.puzzle_input = ''
        self.good_ending = False
        self.interact_cd = 0.0

        # Horror effects
        self.flicker = 0.0
        self.event_t = random.uniform(20, 40)
        self.heartbeat_chan = None
        self.jumpscare_active = False
        self.jumpscare_t = 0.0
        self.jumpscare_kind = 'stalker'
        self._stalker_fear_warning = False
        self.wall_text = None
        self.wall_text_t = 0.0
        self.whisper_text = None
        self.whisper_t = 0.0

        # Ambient audio
        self.ambience_started = False
        self.ambience_chan = None

        # Sprites
        self.sprites = {}
        self.furn_solid = {zn: set() for zn in ZONE_RAW}
        self._rebuild_sprites()
        self._update_objective()

        # ── Minimap difficulty setting ─────────────────────────────────────────
        # Set hard_mode=True to disable the minimap entirely (hard mode).
        # This propagates to HUD so draw_minimap suppresses itself.
        self.hard_mode: bool = False
        self.hud.hard_mode = self.hard_mode

    # ──────────────────────────────────────────────────────────────────────────
    def _make_entities(self, chapter):
        """Spawn chapter-appropriate entities. Escalates each chapter."""
        ents = []
        if chapter == 0:
            # Ground floor only: 1 stalker, 1 crawler, 1 scissors
            e1 = Entity('stalker',  'ground', 18, 12); ents.append(e1)
            e2 = Entity('crawler',  'ground', 28,  4); ents.append(e2)
            e3 = Entity('scissors', 'ground', 10,  8); ents.append(e3)   # NEW
        elif chapter == 1:
            # Ground + Second: keep stalker, add wraith and watcher on 2nd
            e1 = Entity('stalker',  'ground', 18, 12); ents.append(e1)
            e2 = Entity('crawler',  'ground', 28,  4); ents.append(e2)
            e3 = Entity('wraith',   'second', 18,  8); ents.append(e3)
            e4 = Entity('watcher',  'second', 30,  4); ents.append(e4)
        elif chapter == 2:
            # All floors: add phantom on third, brute on second, scissors in attic
            e1 = Entity('stalker',  'ground', 18, 12); ents.append(e1)
            e2 = Entity('crawler',  'ground', 28,  4); ents.append(e2)
            e3 = Entity('wraith',   'second', 18,  8); ents.append(e3)
            e4 = Entity('brute',    'second', 10, 14); ents.append(e4)
            e5 = Entity('phantom',  'third',   9,  3); ents.append(e5)
            e6 = Entity('crawler',  'third',  20,  7); ents.append(e6)
            e7 = Entity('scissors', 'third',  25,  3); ents.append(e7)   # NEW
        else:
            # Chapter 3: all zones, all types + scissors on ground floor too
            e1 = Entity('stalker',  'ground', 18, 12); ents.append(e1)
            e2 = Entity('watcher',  'ground', 32, 14); ents.append(e2)
            e3 = Entity('wraith',   'second', 18,  8); ents.append(e3)
            e4 = Entity('brute',    'second', 10, 14); ents.append(e4)
            e5 = Entity('phantom',  'third',   9,  3); ents.append(e5)
            e6 = Entity('crawler',  'third',  20,  7); ents.append(e6)
            e7 = Entity('phantom',  'outside',15,  5); ents.append(e7)
            e8 = Entity('scissors', 'third',  25,  3); ents.append(e8)   # NEW
            e9 = Entity('scissors', 'ground',  8,  9); ents.append(e9)   # NEW
        return ents

    def _rebuild_sprites(self):
        """Full sprite rebuild from furniture layout + current zone items."""
        self.sprites = {zn: [] for zn in ZONE_RAW}
        self.furn_solid = {zn: set() for zn in ZONE_RAW}

        for entry in FURNITURE_LAYOUT:
            zn, kind, fx, fy, hs, solid = entry
            gen = FURN_GENS.get(kind)
            if gen is None: continue
            surf = gen(int(fx * 31 + fy * 17))

            # Assign interaction tags
            itag = None
            if kind == 'cornerstone':      itag = 'cornerstone'
            elif kind == 'puzzle_panel':   itag = 'puzzle'
            elif kind == 'keystand':       itag = 'keystand'
            # skull removed
            elif kind == 'ritual_circle':  itag = 'ritual'
            elif kind == 'gravestone':     itag = 'gravestone'
            elif kind == 'blood_pool':     itag = 'blood'

            CEILING_KINDS = {'chandelier', 'ceiling_fan', 'ceiling_bulb', 'noose'}
            is_ceiling = kind in CEILING_KINDS
            y_off = 0.0
            fs = FurnitureSprite(fx, fy, surf, kind, h_scale=hs,
                                 y_off=y_off, solid=solid, interact=itag, ceiling=is_ceiling)
            self.sprites[zn].append(fs)
            if solid:
                self.furn_solid[zn].add((int(fx), int(fy)))

        self._rebuild_items()

    def _rebuild_items(self):
        """Refresh only item sprites (called after pickup)."""
        for zn, zone in self.zones.items():
            # Remove old item sprites
            self.sprites[zn] = [s for s in self.sprites[zn] if s.kind == 'furn']
            for (ix, iy), iid in zone.items.items():
                item = ITEMS.get(iid, {})
                if iid.startswith('note_'):      c = (220, 180, 60)
                elif iid.startswith('key_'):     c = (220, 200, 80)
                elif iid in ('remedy','bandage'): c = (60, 200, 80)
                else:                             c = (180, 120, 60)
                sp = Sprite(ix, iy, c, item.get('name', iid), iid)
                sp.h_scale = (0.18 if iid.startswith('key_') else
                              0.16 if iid.startswith('note_') else 0.20)
                sp.y_off = 0.0
                self.sprites[zn].append(sp)

    def _update_objective(self):
        p = self.player
        if self.chapter == 0:
            nc = sum(1 for n in p.notes_collected if n.startswith('note_g'))
            if nc < 4:
                self.hud.objective_text = f"Find all Notes on Ground Floor ({nc}/4)"
            elif 'key_second' not in p.inventory:
                self.hud.objective_text = "Clue found! Solve the Ground Floor PUZZLE PANEL"
            else:
                self.hud.objective_text = "Use Stairwell Key — go to [S] stairs"
        elif self.chapter == 1:
            nc = sum(1 for n in p.notes_collected if n.startswith('note_s'))
            if nc < 4:
                self.hud.objective_text = f"Find all Notes on Second Floor ({nc}/4)"
            elif 'key_third' not in p.inventory:
                self.hud.objective_text = "Clue in Elara's Diary — solve the 2nd Floor PUZZLE PANEL"
            else:
                self.hud.objective_text = "Climb to the Attic — use [S] stairs"
        elif self.chapter == 2:
            nc = sum(1 for n in p.notes_collected if n.startswith('note_t'))
            if nc < 3:
                self.hud.objective_text = f"Find all Notes in the Attic ({nc}/3)"
            elif 'key_exit' not in p.inventory:
                self.hud.objective_text = "Final Confession reveals the year — solve Attic PUZZLE PANEL"
            else:
                self.hud.objective_text = "Escape! Use [X] exit in ground floor or attic"
        elif self.chapter == 3:
            self.hud.objective_text = "Reach the GATE in the garden — walk to it!"

    # ──────────────────────────────────────────────────────────────────────────
    # Each scene: id, duration, caption (typewriter), draw method name
    CS_SCENES = [
        ('phone_missed',  8.0,  "scene_phone_missed"),
        ('phone_texts',   8.0,  "scene_phone_texts"),
        ('police',        9.0,  "scene_police"),
        ('street',        8.0,  "scene_street"),
        ('old_woman',     7.0,  "scene_old_woman"),
        ('mansion',       9.0,  "scene_mansion"),
        ('gate',          7.0,  "scene_gate"),
    ]

    def _init_cutscene(self):
        self._cs_idx   = 0
        self._cs_t     = 0.0
        self._cs_chars = 0.0   # typewriter for caption
        self._cs_caption_done = False

    # ── shared helpers ────────────────────────────────────────────────────────
    def _cs_vignette(self, strength=140):
        scr = self.screen; W, H = WIDTH, HEIGHT
        vig = pygame.Surface((W, H), pygame.SRCALPHA)
        for r in range(max(W, H) // 2, 0, -10):
            a = max(0, int(strength * (1 - r / (max(W, H) / 2))))
            pygame.draw.ellipse(vig, (0, 0, 0, a),
                                (W // 2 - r, H // 2 - r, r * 2, r * 2))
        scr.blit(vig, (0, 0))

    def _cs_fade_overlays(self, dur):
        scr = self.screen; W, H = WIDTH, HEIGHT
        # fade in
        fi = min(1.0, self._cs_t / 0.6)
        if fi < 1.0:
            ov = pygame.Surface((W, H), pygame.SRCALPHA)
            ov.fill((0, 0, 0, int((1 - fi) * 255)))
            scr.blit(ov, (0, 0))
        # fade out
        fo_start = dur - 0.7
        if self._cs_t >= fo_start:
            fo = min(1.0, (self._cs_t - fo_start) / 0.7)
            ov2 = pygame.Surface((W, H), pygame.SRCALPHA)
            ov2.fill((0, 0, 0, int(fo * 255)))
            scr.blit(ov2, (0, 0))

    def _cs_caption(self, text, y_frac=0.88):
        scr = self.screen; W, H = WIDTH, HEIGHT
        fnt = self.fonts['med']
        # black letterbox bar
        bar = pygame.Surface((W, 44), pygame.SRCALPHA)
        bar.fill((0, 0, 0, 180))
        bar_y = int(H * y_frac) - 4
        scr.blit(bar, (0, bar_y))
        visible = text[:int(self._cs_chars)]
        surf = fnt.render(visible, True, C_BONE)
        scr.blit(surf, (W // 2 - surf.get_width() // 2, bar_y + 8))

    def _cs_hint(self):
        scr = self.screen; W, H = WIDTH, HEIGHT
        fnt = self.fonts['tiny']
        a = int(110 + 50 * math.sin(time.time() * 2.2))
        s = fnt.render("SPACE / ENTER — next", True, (80, 80, 80))
        s.set_alpha(a)
        scr.blit(s, (W // 2 - s.get_width() // 2, H - 18))

    def _cs_dot_progress(self):
        scr = self.screen; W, H = WIDTH, HEIGHT
        n = len(self.CS_SCENES)
        for i in range(n):
            col = (180, 140, 60) if i == self._cs_idx else (40, 40, 40)
            pygame.draw.circle(scr, col, (W // 2 - n * 10 + i * 20, H - 32), 4)

    # ── SCENE 1 — phone, missed calls ────────────────────────────────────────
    def scene_phone_missed(self):
        scr = self.screen; W, H = WIDTH, HEIGHT; t = self._cs_t
        scr.fill((10, 10, 14))
        self._cs_vignette(160)

        # Phone body
        pw, ph = 200, 360
        px, py = W // 2 - pw // 2, H // 2 - ph // 2 - 20
        pygame.draw.rect(scr, (28, 28, 32), (px - 6, py - 6, pw + 12, ph + 12), border_radius=22)
        pygame.draw.rect(scr, (18, 18, 22), (px, py, pw, ph), border_radius=16)
        # screen glow
        glow = pygame.Surface((pw, ph), pygame.SRCALPHA)
        glow.fill((30, 60, 100, 60))
        scr.blit(glow, (px, py))
        pygame.draw.rect(scr, (50, 120, 200), (px, py, pw, ph), 2, border_radius=16)

        # Status bar
        pygame.draw.rect(scr, (20, 20, 28), (px, py, pw, 28))
        fnt_s = self.fonts['tiny']
        fnt_m = self.fonts['med']
        fnt_l = self.fonts['large']
        scr.blit(fnt_s.render("11:47 PM", True, (200, 200, 210)), (px + 8, py + 6))
        scr.blit(fnt_s.render("No Signal", True, (180, 60, 60)), (px + pw - 72, py + 6))

        # Big missed call icon — red phone with X
        icon_y = py + 55
        pygame.draw.circle(scr, (80, 15, 15), (W // 2, icon_y + 28), 38)
        pygame.draw.circle(scr, (160, 25, 25), (W // 2, icon_y + 28), 34)
        # phone handset shape
        pygame.draw.arc(scr, (240, 240, 240),
                        (W // 2 - 14, icon_y + 14, 28, 28), math.pi * 0.1, math.pi * 0.9, 5)
        pygame.draw.line(scr, (240, 240, 240), (W // 2 - 14, icon_y + 28), (W // 2 - 20, icon_y + 40), 5)
        pygame.draw.line(scr, (240, 240, 240), (W // 2 + 14, icon_y + 28), (W // 2 + 20, icon_y + 40), 5)
        # X mark
        pygame.draw.line(scr, (255, 80, 80), (W // 2 + 18, icon_y + 10), (W // 2 + 30, icon_y + 22), 3)
        pygame.draw.line(scr, (255, 80, 80), (W // 2 + 30, icon_y + 10), (W // 2 + 18, icon_y + 22), 3)

        # "MAYA" caller name
        name_s = fnt_l.render("Elara", True, (240, 230, 210))
        scr.blit(name_s, (W // 2 - name_s.get_width() // 2, icon_y + 76))

        # Missed calls count — animates in
        if t > 1.0:
            n_calls = min(7, int((t - 1.0) * 3))
            for ci in range(n_calls):
                call_y = icon_y + 114 + ci * 22
                if call_y > py + ph - 10: break
                alpha = min(255, int((t - 1.0 - ci * 0.33) * 400))
                cs = pygame.Surface((pw - 20, 20), pygame.SRCALPHA)
                cs.fill((140, 20, 20, max(0, min(80, alpha))))
                scr.blit(cs, (px + 10, call_y))
                label = fnt_s.render(f"Missed call  ·  {['11:12 PM','10:55 PM','10:31 PM','9:48 PM','9:02 PM','8:17 PM','7:44 PM'][ci]}", True, (220, 100, 100))
                label.set_alpha(max(0, min(255, alpha)))
                scr.blit(label, (px + 16, call_y + 2))

        # Pulsing red notification ring
        pulse = 0.5 + 0.5 * math.sin(t * 4)
        ring_r = int(42 + pulse * 6)
        ring_surf = pygame.Surface((ring_r * 2, ring_r * 2), pygame.SRCALPHA)
        pygame.draw.circle(ring_surf, (180, 30, 30, int(60 * pulse)), (ring_r, ring_r), ring_r, 3)
        scr.blit(ring_surf, (W // 2 - ring_r, icon_y + 28 - ring_r))

        self._cs_caption("7 missed calls. Elara won't pick up.")

    # ── SCENE 2 — phone, unread texts ────────────────────────────────────────
    def scene_phone_texts(self):
        scr = self.screen; W, H = WIDTH, HEIGHT; t = self._cs_t
        scr.fill((10, 10, 14))
        self._cs_vignette(160)

        pw, ph = 220, 370
        px, py = W // 2 - pw // 2, H // 2 - ph // 2 - 10
        pygame.draw.rect(scr, (28, 28, 32), (px - 6, py - 6, pw + 12, ph + 12), border_radius=22)
        pygame.draw.rect(scr, (18, 18, 22), (px, py, pw, ph), border_radius=16)
        pygame.draw.rect(scr, (40, 100, 160), (px, py, pw, ph), 2, border_radius=16)

        fnt_s = self.fonts['tiny']; fnt_m = self.fonts['med']
        # Header
        pygame.draw.rect(scr, (22, 22, 30), (px, py, pw, 36))
        hdr = fnt_m.render("Elara  💬", True, (220, 210, 200))
        scr.blit(hdr, (W // 2 - hdr.get_width() // 2, py + 6))
        pygame.draw.line(scr, (40, 40, 55), (px, py + 36), (px + pw, py + 36), 1)

        # Messages — mine on right (blue), hers on left (grey/unread)
        msgs = [
            ('me',   "Elara where are you?",       "8:02 PM",  True),
            ('me',   "Please call me back",        "8:45 PM",  True),
            ('me',   "I'm getting worried",        "9:10 PM",  True),
            ('me',   "MOM is asking about you",    "9:33 PM",  True),
            ('me',   "MAYA PICK UP",               "10:55 PM", True),
            ('me',   "I'm coming to find you",     "11:40 PM", True),
        ]
        msg_y = py + 44
        for mi, (who, txt, ts, delivered) in enumerate(msgs):
            if t < mi * 0.6 + 0.5: break
            alpha = min(255, int((t - mi * 0.6 - 0.5) * 350))
            bubble_w = min(pw - 30, fnt_s.size(txt)[0] + 20)
            if who == 'me':
                bx = px + pw - bubble_w - 8
                bc = (30, 80, 160)
                tc = (210, 230, 255)
            else:
                bx = px + 8
                bc = (45, 45, 55)
                tc = (200, 200, 200)
            bubble = pygame.Surface((bubble_w, 28), pygame.SRCALPHA)
            pygame.draw.rect(bubble, (*bc, max(0, min(220, alpha))), (0, 0, bubble_w, 28), border_radius=10)
            scr.blit(bubble, (bx, msg_y))
            txt_s = fnt_s.render(txt, True, tc)
            txt_s.set_alpha(max(0, min(255, alpha)))
            scr.blit(txt_s, (bx + 10, msg_y + 6))
            ts_s = fnt_s.render(ts, True, (80, 80, 90))
            ts_s.set_alpha(max(0, min(180, alpha)))
            scr.blit(ts_s, (bx + bubble_w - ts_s.get_width() - 2, msg_y + 30))
            msg_y += 46

        # "Delivered" / double tick
        if t > 3.5:
            tick = fnt_s.render("✓✓ Delivered — No reply", True, (80, 80, 100))
            scr.blit(tick, (W // 2 - tick.get_width() // 2, py + ph - 28))

        self._cs_caption("Texts sent. Nothing coming back.")

    # ── SCENE 3 — police station ──────────────────────────────────────────────
    def scene_police(self):
        scr = self.screen; W, H = WIDTH, HEIGHT; t = self._cs_t
        scr.fill((14, 14, 18))
        fnt_s = self.fonts['tiny']; fnt_m = self.fonts['med']; fnt_l = self.fonts['large']

        # Room — tiled floor
        floor_y = H * 2 // 3
        for fx in range(0, W, 60):
            shade = 22 if (fx // 60) % 2 == 0 else 18
            pygame.draw.rect(scr, (shade, shade, shade + 4), (fx, floor_y, 60, H - floor_y))
        # back wall
        pygame.draw.rect(scr, (28, 28, 36), (0, 0, W, floor_y))
        # desk counter
        desk_x, desk_y, desk_w, desk_h = W // 2 - 180, floor_y - 80, 360, 80
        pygame.draw.rect(scr, (55, 42, 30), (desk_x, desk_y, desk_w, desk_h))
        pygame.draw.rect(scr, (70, 54, 36), (desk_x, desk_y, desk_w, 10))
        pygame.draw.rect(scr, (38, 28, 18), (desk_x, desk_y + 10, desk_w, desk_h - 10))

        # Police badge / sign
        pygame.draw.rect(scr, (20, 30, 70), (W // 2 - 100, 30, 200, 44))
        pygame.draw.rect(scr, (40, 60, 140), (W // 2 - 100, 30, 200, 44), 2)
        badge = fnt_m.render("POLICE DEPT.", True, (180, 190, 220))
        scr.blit(badge, (W // 2 - badge.get_width() // 2, 42))

        # Overhead fluorescent flicker
        flicker = 0.85 + 0.15 * math.sin(t * 47 + math.sin(t * 13) * 3)
        light_col = (int(200 * flicker), int(210 * flicker), int(180 * flicker))
        pygame.draw.rect(scr, light_col, (W // 2 - 120, 0, 240, 8))
        light_surf = pygame.Surface((W, H), pygame.SRCALPHA)
        pygame.draw.rect(light_surf, (*light_col, 18), (0, 0, W, H))
        scr.blit(light_surf, (0, 0))

        # Officer silhouette (behind desk)
        off_x, off_y = W // 2 - 30, desk_y - 120
        # body
        pygame.draw.rect(scr, (35, 45, 80), (off_x - 30, off_y + 40, 60, 80))
        # head
        pygame.draw.circle(scr, (50, 40, 35), (off_x, off_y + 30), 28)
        # cap
        pygame.draw.rect(scr, (25, 35, 70), (off_x - 32, off_y + 4, 64, 14))
        pygame.draw.rect(scr, (20, 28, 60), (off_x - 22, off_y - 4, 44, 12))

        # Protag silhouette (this side of desk)
        prot_x = W // 2 + 160
        pygame.draw.rect(scr, (30, 28, 25), (prot_x - 20, floor_y - 110, 40, 90))
        pygame.draw.circle(scr, (45, 38, 32), (prot_x, floor_y - 120), 22)

        # Dialogue bubbles — timed
        dialogs = [
            (0.8,  'officer', "Name of the missing person?"),
            (2.2,  'player',  "Elara. Elara Reeves. My sister."),
            (3.6,  'officer', "How long missing?"),
            (4.6,  'player',  "Three days. She came to the old part of town."),
            (6.0,  'officer', "We'll file a report. Come back in 48 hours."),
            (7.2,  'player',  "48 hours?! She could be anywhere!"),
        ]
        for (dt_start, who, text) in dialogs:
            if t < dt_start: break
            alpha = min(255, int((t - dt_start) * 300))
            fade_out = max(0, min(255, int((t - dt_start - 1.0) * -120 + 255))) if t > dt_start + 1.0 else 255
            final_a = min(alpha, fade_out)
            bw = min(W - 100, fnt_s.size(text)[0] + 24)
            if who == 'officer':
                bx = W // 2 - 200
                bc = (30, 50, 90)
                tc = (180, 200, 240)
                tail_x = bx + 20
            else:
                bx = W // 2 + 200 - bw
                bc = (50, 38, 28)
                tc = (230, 210, 185)
                tail_x = bx + bw - 20
            bubble = pygame.Surface((bw, 30), pygame.SRCALPHA)
            pygame.draw.rect(bubble, (*bc, max(0, min(200, final_a))), (0, 0, bw, 30), border_radius=10)
            scr.blit(bubble, (bx, desk_y - 160))
            ts = fnt_s.render(text, True, tc)
            ts.set_alpha(max(0, min(255, final_a)))
            scr.blit(ts, (bx + 12, desk_y - 152))

        self._cs_vignette(100)
        self._cs_caption("The police filed a report. And did nothing.")

    # ── SCENE 4 — searching the street ───────────────────────────────────────
    def scene_street(self):
        scr = self.screen; W, H = WIDTH, HEIGHT; t = self._cs_t
        # Night sky gradient
        for y in range(H):
            frac = y / H
            r = int(6 + 8 * frac); g = int(6 + 6 * frac); b = int(14 + 10 * frac)
            pygame.draw.line(scr, (r, g, b), (0, y), (W, y))

        # Stars
        rng = random.Random(42)
        for _ in range(80):
            sx = rng.randint(0, W); sy = rng.randint(0, H // 2)
            twinkle = 0.6 + 0.4 * math.sin(t * 2.1 + sx * 0.05)
            sa = int(180 * twinkle)
            pygame.draw.circle(scr, (200, 200, 220), (sx, sy), 1)

        # Street
        street_y = H * 3 // 5
        pygame.draw.rect(scr, (20, 20, 22), (0, street_y, W, H - street_y))
        # lane markings
        for lx in range(-int(t * 40) % 120 - 120, W + 120, 120):
            pygame.draw.rect(scr, (80, 70, 30), (lx, street_y + (H - street_y) // 2 - 3, 70, 6))

        # Buildings silhouette
        bld_data = [(0,200,120,H),(140,160,80,H),(230,190,100,H),(340,170,90,H),
                    (440,210,130,H),(580,180,100,H),(690,200,110,H),(810,160,120,H),
                    (940,190,90,H),(1040,180,100,H),(1150,200,120,H)]
        for bx, bh, bw, _ in bld_data:
            pygame.draw.rect(scr, (16, 16, 20), (bx, H - bh - 30, bw, bh + 30))
            # random windows
            rng2 = random.Random(bx)
            for wy in range(H - bh - 10, H - 60, 28):
                for wx in range(bx + 8, bx + bw - 8, 22):
                    if rng2.random() > 0.5:
                        wc = (80, 70, 30) if rng2.random() > 0.3 else (16, 16, 20)
                        pygame.draw.rect(scr, wc, (wx, wy, 10, 14))

        # Street lamps
        for lp_x in range(100, W, 280):
            pole_y = street_y - 10
            pygame.draw.line(scr, (50, 48, 45), (lp_x, pole_y), (lp_x, pole_y - 90), 3)
            pygame.draw.line(scr, (50, 48, 45), (lp_x, pole_y - 90), (lp_x + 22, pole_y - 90), 2)
            # lamp glow cone
            glow_surf = pygame.Surface((120, 100), pygame.SRCALPHA)
            for gr in range(50, 0, -4):
                ga = int(30 * (1 - gr / 50))
                pygame.draw.ellipse(glow_surf, (200, 180, 80, ga),
                                    (60 - gr, 0, gr * 2, gr * 2))
            scr.blit(glow_surf, (lp_x + 22 - 60, pole_y - 90 - 10))
            pygame.draw.circle(scr, (220, 200, 120), (lp_x + 22, pole_y - 90), 5)

        # Protag walking — animated
        walk_x = int(W * 0.35 + math.sin(t * 0.3) * 20)
        walk_bob = int(math.sin(t * 6) * 3)
        pw_y = street_y - 85 + walk_bob
        pygame.draw.rect(scr, (38, 32, 28), (walk_x - 14, pw_y + 40, 28, 50))
        pygame.draw.circle(scr, (55, 44, 36), (walk_x, pw_y + 30), 20)
        # arm holding phone
        phone_glow = pygame.Surface((30, 18), pygame.SRCALPHA)
        phone_glow.fill((40, 100, 200, 160))
        scr.blit(phone_glow, (walk_x + 10, pw_y + 52))
        pygame.draw.rect(scr, (60, 140, 220), (walk_x + 10, pw_y + 52, 20, 14), 1)
        # walking legs
        leg_swing = math.sin(t * 6)
        pygame.draw.line(scr, (30, 26, 22),
                         (walk_x - 6, pw_y + 88), (walk_x - 6 + int(leg_swing * 10), pw_y + 115), 5)
        pygame.draw.line(scr, (30, 26, 22),
                         (walk_x + 6, pw_y + 88), (walk_x + 6 - int(leg_swing * 10), pw_y + 115), 5)

        # Floating "no response" labels drift up
        for fi in range(3):
            fx_off = [-60, 0, 50][fi]
            fy_phase = (t * 28 + fi * 45) % 80
            fa = max(0, min(200, int(fy_phase * 4) if fy_phase < 30 else int((80 - fy_phase) * 8)))
            fl = self.fonts['tiny'].render(["No answer.", "Please...", "Elara?"][fi], True, (180, 80, 80))
            fl.set_alpha(fa)
            scr.blit(fl, (walk_x + fx_off, pw_y - int(fy_phase) - 10))

        self._cs_vignette(120)
        self._cs_caption("Hours of searching. Every call goes to voicemail.")

    # ── SCENE 5 — old woman pointing ─────────────────────────────────────────
    def scene_old_woman(self):
        scr = self.screen; W, H = WIDTH, HEIGHT; t = self._cs_t
        scr.fill((8, 8, 10))

        # Alley / narrow street bg
        for y in range(H):
            frac = y / H
            pygame.draw.line(scr, (int(10 + 8 * frac), int(8 + 6 * frac), int(12 + 10 * frac)),
                             (0, y), (W, y))
        # walls
        pygame.draw.rect(scr, (20, 18, 16), (0, 0, W // 3, H))
        pygame.draw.rect(scr, (18, 16, 14), (W * 2 // 3, 0, W // 3, H))
        # cobbles
        cob_y = H * 2 // 3
        for cy in range(cob_y, H, 20):
            for cx in range(0, W, 35):
                shade = 22 + ((cx // 35 + cy // 20) % 3) * 4
                pygame.draw.rect(scr, (shade, shade - 2, shade - 4), (cx + 2, cy + 2, 30, 14))

        # Old woman silhouette — left side
        ow_x, ow_y = W // 3 - 40, cob_y - 130
        pygame.draw.circle(scr, (40, 35, 30), (ow_x, ow_y + 20), 18)  # head
        # shawl / hunched body
        pygame.draw.polygon(scr, (35, 30, 26),
                            [(ow_x - 22, ow_y + 36), (ow_x + 20, ow_y + 36),
                             (ow_x + 14, ow_y + 100), (ow_x - 16, ow_y + 100)])
        # walking stick
        pygame.draw.line(scr, (55, 44, 30), (ow_x + 20, ow_y + 60), (ow_x + 32, ow_y + 110), 3)

        # Pointing arm — animates in
        arm_prog = min(1.0, max(0.0, (t - 1.5) / 0.8))
        arm_end_x = ow_x + 22 + int(arm_prog * 80)
        arm_end_y = ow_y + 50 - int(arm_prog * 10)
        if arm_prog > 0:
            pygame.draw.line(scr, (40, 34, 28), (ow_x + 14, ow_y + 52),
                             (arm_end_x, arm_end_y), 4)
            # finger
            pygame.draw.line(scr, (50, 42, 34), (arm_end_x, arm_end_y),
                             (arm_end_x + int(arm_prog * 18), arm_end_y - int(arm_prog * 6)), 3)

        # Protag — right, listening
        pr_x, pr_y = W * 2 // 3 - 60, cob_y - 110
        pygame.draw.circle(scr, (55, 46, 38), (pr_x, pr_y + 20), 20)
        pygame.draw.rect(scr, (38, 34, 28), (pr_x - 16, pr_y + 38, 32, 60))

        # Direction arrow (far right — where she's pointing)
        if t > 2.5:
            arr_alpha = min(255, int((t - 2.5) * 200))
            arr_x = W - 120
            arr_y = H // 2
            pulse = 0.5 + 0.5 * math.sin(t * 3)
            for ai in range(3):
                ax = arr_x + ai * 20
                arr_surf = pygame.Surface((30, 30), pygame.SRCALPHA)
                a_val = max(0, int(arr_alpha * (0.4 + 0.6 * (ai == 2)) * pulse))
                pygame.draw.polygon(arr_surf, (160, 100, 30, a_val),
                                    [(0, 8), (18, 15), (0, 22)])
                scr.blit(arr_surf, (ax, arr_y))

        # Speech bubble
        if t > 1.2:
            bubble_alpha = min(200, int((t - 1.2) * 300))
            line1 = '"Stay away from that place."'
            line2 = "No one who goes there comes back."
            for li, ln in enumerate([line1, line2]):
                ls = self.fonts['tiny'].render(ln, True, (190, 170, 140))
                ls.set_alpha(bubble_alpha)
                scr.blit(ls, (ow_x + 36, ow_y - 30 + li * 18))

        self._cs_vignette(140)
        self._cs_caption('"Nobody goes near that place," she whispers.')

    # ── SCENE 6 — mansion reveal ──────────────────────────────────────────────
    def scene_mansion(self):
        scr = self.screen; W, H = WIDTH, HEIGHT; t = self._cs_t
        reveal = min(1.0, t / 2.5)

        # Sky — deep purple-black
        for y in range(H):
            frac = y / H
            r = int(8 + 6 * frac * reveal)
            g = int(4 + 4 * frac * reveal)
            b = int(16 + 10 * frac * reveal)
            pygame.draw.line(scr, (r, g, b), (0, y), (W, y))

        # Moon
        moon_alpha = int(220 * reveal)
        moon_surf = pygame.Surface((80, 80), pygame.SRCALPHA)
        pygame.draw.circle(moon_surf, (200, 195, 170, moon_alpha), (40, 40), 36)
        pygame.draw.circle(moon_surf, (170, 165, 140, moon_alpha // 2), (52, 30), 14)
        scr.blit(moon_surf, (W - 140, 30))

        # Clouds drifting
        for ci in range(4):
            cx = int((W * 0.2 + ci * W * 0.25 - t * 12) % (W + 200) - 100)
            cy = 60 + ci * 22
            cloud_surf = pygame.Surface((140, 40), pygame.SRCALPHA)
            pygame.draw.ellipse(cloud_surf, (20, 16, 26, int(160 * reveal)), (0, 10, 140, 30))
            pygame.draw.ellipse(cloud_surf, (20, 16, 26, int(140 * reveal)), (20, 0, 80, 34))
            scr.blit(cloud_surf, (cx, cy))

        # Ground / overgrown lawn
        ground_y = H * 3 // 5
        pygame.draw.rect(scr, (10, 16, 8), (0, ground_y, W, H - ground_y))
        # Weeds / grass tufts
        rng = random.Random(7)
        for gi in range(60):
            gx = rng.randint(0, W); gy = rng.randint(ground_y, H)
            gh = rng.randint(8, 22)
            gc = (int(15 + rng.randint(0, 20)), int(25 + rng.randint(0, 18)), int(10 + rng.randint(0, 12)))
            pygame.draw.line(scr, gc, (gx, gy), (gx + rng.randint(-5, 5), gy - gh), 1)

        # Fence / iron gate
        fence_y = ground_y + 10
        for fx in range(0, W, 28):
            col = (50, 48, 44) if fx % 84 != 0 else (65, 60, 52)
            pygame.draw.rect(scr, col, (fx + 10, fence_y - 50, 6, 60))
            pygame.draw.polygon(scr, col,
                [(fx + 10, fence_y - 50), (fx + 13, fence_y - 60), (fx + 16, fence_y - 50)])

        # Dead trees either side
        for tx, side in [(W // 6, -1), (W * 5 // 6, 1)]:
            tree_base = ground_y + 5
            pygame.draw.line(scr, (22, 18, 14), (tx, tree_base), (tx, tree_base - 160), 8)
            for bi in range(6):
                angle = math.pi * (0.2 + bi * 0.28) * side
                blen = 40 + bi * 8
                ex = tx + int(math.cos(angle) * blen)
                ey = (tree_base - 80 - bi * 12) + int(math.sin(angle) * 20)
                pygame.draw.line(scr, (22, 18, 14), (tx, tree_base - 80 - bi * 12), (ex, ey), 3)

        # MANSION — drawn progressively
        mx, my = W // 2 - 160, ground_y - 220
        mw, mh = 320, 220

        # Main body
        mansion_surf = pygame.Surface((mw, mh), pygame.SRCALPHA)
        mansion_surf.fill((0, 0, 0, 0))
        a = int(240 * reveal)
        pygame.draw.rect(mansion_surf, (22, 18, 15, a), (0, 60, mw, mh - 60))
        # roof peaks
        pygame.draw.polygon(mansion_surf, (18, 14, 12, a),
                            [(0, 60), (80, 0), (160, 60)])
        pygame.draw.polygon(mansion_surf, (16, 12, 10, a),
                            [(120, 60), (200, 10), (280, 60)])
        pygame.draw.polygon(mansion_surf, (18, 14, 12, a),
                            [(240, 60), (320, 20), (320, 60)])
        # chimney
        pygame.draw.rect(mansion_surf, (25, 20, 17, a), (60, -20, 20, 80))
        pygame.draw.rect(mansion_surf, (25, 20, 17, a), (230, -10, 18, 70))
        # windows (dark, except one)
        for wx, wy, ww, wh in [(20,80,40,50),(100,80,40,50),(180,80,40,50),(260,80,40,50),
                                (50,150,30,40),(130,150,50,40),(230,150,30,40)]:
            pygame.draw.rect(mansion_surf, (12, 10, 8, a), (wx, wy, ww, wh))
            pygame.draw.rect(mansion_surf, (35, 30, 25, a), (wx, wy, ww, wh), 2)
        # The ONE lit window — animated flicker
        if t > 1.8:
            light_flicker = 0.5 + 0.5 * math.sin(t * 7.3 + math.sin(t * 3.1) * 2)
            lw_alpha = int(min(255, (t - 1.8) * 200) * reveal)
            lit = pygame.Surface((38, 48), pygame.SRCALPHA)
            lit.fill((int(180 * light_flicker), int(130 * light_flicker), int(40 * light_flicker),
                      lw_alpha))
            mansion_surf.blit(lit, (181, 81))
            # glow halo
            for gr in range(25, 0, -4):
                ga = int(lw_alpha * 0.3 * (1 - gr / 25))
                halo = pygame.Surface((gr * 2, gr * 2), pygame.SRCALPHA)
                pygame.draw.ellipse(halo, (180, 130, 40, ga), (0, 0, gr * 2, gr * 2))
                mansion_surf.blit(halo, (200 - gr, 105 - gr))

        # Front door
        pygame.draw.rect(mansion_surf, (16, 12, 8, a), (mw // 2 - 20, mh - 60, 40, 60))
        pygame.draw.rect(mansion_surf, (30, 24, 16, a), (mw // 2 - 20, mh - 60, 40, 60), 2)

        scr.blit(mansion_surf, (mx, my))

        # Lit window text cue
        if t > 2.5:
            cue_alpha = min(255, int((t - 2.5) * 180))
            cue = self.fonts['tiny'].render("A light... moving...", True, (200, 160, 60))
            cue.set_alpha(cue_alpha)
            scr.blit(cue, (mx + 190, my + 72))

        self._cs_vignette(180)
        self._cs_caption("At the end of the lane — the Voss mansion. And a light inside.")

    # ── SCENE 7 — stepping through the gate ──────────────────────────────────
    def scene_gate(self):
        scr = self.screen; W, H = WIDTH, HEIGHT; t = self._cs_t
        # Near-black, red tint
        for y in range(H):
            frac = y / H
            pygame.draw.line(scr, (int(8 + 10 * frac), int(4 + 4 * frac), int(6 + 6 * frac)),
                             (0, y), (W, y))

        ground_y = H * 2 // 3
        pygame.draw.rect(scr, (10, 14, 8), (0, ground_y, W, H - ground_y))

        # Iron gate — two halves swinging open over time
        gate_open = min(1.0, max(0.0, (t - 0.8) / 2.0))
        gate_w = 120; gate_h = 180; gate_y = ground_y - gate_h
        cx = W // 2

        for side in [-1, 1]:
            angle_rad = gate_open * math.pi * 0.4 * side
            # gate bars
            for bar in range(5):
                bx_local = bar * (gate_w // 5) + 8
                # rotate around hinge
                hinge_x = cx + side * 6
                world_bx = bx_local * side
                rx = hinge_x + int(math.cos(angle_rad) * world_bx - math.sin(angle_rad) * 0)
                pygame.draw.line(scr, (50, 48, 44),
                                 (rx, gate_y),
                                 (rx + int(math.sin(angle_rad) * gate_h * 0.1), gate_y + gate_h), 4)
                pygame.draw.polygon(scr, (55, 52, 48),
                                    [(rx - 2, gate_y), (rx + 2, gate_y), (rx, gate_y - 10)])
            # hinge post
            pygame.draw.rect(scr, (40, 38, 35), (cx + side * (gate_w - 4) - 4, gate_y - 10, 8, gate_h + 16))

        # Path leading to mansion door (perspective lines)
        path_col = (16, 14, 12)
        pygame.draw.polygon(scr, path_col,
                            [(cx - 80, ground_y), (cx + 80, ground_y),
                             (cx + 20, ground_y - 120), (cx - 20, ground_y - 120)])
        for pi in range(5):
            py_l = ground_y - pi * 24
            pw_l = 80 - pi * 12
            pygame.draw.line(scr, (22, 20, 18),
                             (cx - pw_l, py_l), (cx + pw_l, py_l), 1)

        # Protag stepping through — moves forward
        walk_progress = min(1.0, max(0.0, (t - 1.5) / 3.0))
        prot_x = cx
        prot_y = int(ground_y - 20 - walk_progress * 80)
        prot_scale = 1.0 - walk_progress * 0.4
        pr = int(20 * prot_scale)
        pygame.draw.circle(scr, (55, 46, 38), (prot_x, prot_y - int(25 * prot_scale)), pr)
        pygame.draw.rect(scr, (38, 34, 28),
                         (prot_x - int(16 * prot_scale), prot_y - int(4 * prot_scale),
                          int(32 * prot_scale), int(55 * prot_scale)))

        # Gate CLANG — visual flash when gate swings
        if 0.8 < t < 1.2:
            flash_a = int(180 * (1 - abs(t - 1.0) / 0.2))
            flash = pygame.Surface((W, H), pygame.SRCALPHA)
            flash.fill((80, 40, 10, flash_a))
            scr.blit(flash, (0, 0))

        # Gate swinging shut effect (late)
        if t > 5.0:
            shut_progress = min(1.0, (t - 5.0) / 1.2)
            shut_a = int(shut_progress * 180)
            gate_shut = pygame.Surface((W, H), pygame.SRCALPHA)
            # two bar silhouettes closing
            bar_w = int(shut_progress * W // 2)
            pygame.draw.rect(gate_shut, (8, 6, 5, shut_a), (0, 0, bar_w, H))
            pygame.draw.rect(gate_shut, (8, 6, 5, shut_a), (W - bar_w, 0, bar_w, H))
            scr.blit(gate_shut, (0, 0))

        self._cs_vignette(200)
        if t < 4.5:
            self._cs_caption("You push through the gate. It groans on rusted hinges.")
        else:
            self._cs_caption("Behind you — the gate swings shut.")

    # ── cutscene controller ───────────────────────────────────────────────────
    def _init_cutscene(self):
        self._cs_idx   = 0
        self._cs_t     = 0.0
        self._cs_chars = 0.0
        self._cs_caption_done = False

    def _draw_cutscene(self):
        scr = self.screen; W, H = WIDTH, HEIGHT
        scenes = self.CS_SCENES
        if self._cs_idx >= len(scenes):
            self.chapter = 0; self.state = self.ST_CHAPTER
            return

        sid, dur, draw_fn = scenes[self._cs_idx]
        getattr(self, draw_fn)()          # draw scene artwork + caption

        self._cs_dot_progress()
        self._cs_hint()
        self._cs_fade_overlays(dur)

    def _update_cutscene(self, dt):
        scenes = self.CS_SCENES
        if self._cs_idx >= len(scenes):
            self.chapter = 0; self.state = self.ST_CHAPTER
            return

        sid, dur, draw_fn = scenes[self._cs_idx]
        self._cs_t     += dt
        # caption typewriter — 32 chars/sec
        self._cs_chars  = min(200, self._cs_chars + dt * 32)

        if self._cs_t >= dur:
            self._cs_idx  += 1
            self._cs_t     = 0.0
            self._cs_chars = 0.0
            if self._cs_idx >= len(scenes):
                self.chapter = 0; self.state = self.ST_CHAPTER

    # ──────────────────────────────────────────────────────────────────────────
    def run(self):
        running = True
        while running:
            dt = min(0.05, self.clock.tick(FPS_TARGET) / 1000.0)
            for ev in pygame.event.get():
                if ev.type == pygame.QUIT: running = False
                r = self._handle_event(ev)
                if r == 'quit': running = False
                elif r == 'restart': self.__init__(); break
            else:
                self._update(dt)
                self._draw()
                pygame.display.flip()
        if SFX: SFX.stop_all()
        pygame.quit()

    def _handle_event(self, ev):
        if ev.type != pygame.KEYDOWN: return None
        k = ev.key

        # ── Global ────────────────────────────────────────────────────────────
        if k == pygame.K_F5 and self.state == self.ST_PLAY:
            self._save(); return
        if k == pygame.K_F9:
            self._load(); return

        # ── Cutscene (skip on SPACE or ENTER) ────────────────────────────────
        if self.state == self.ST_CUTSCENE:
            if k in (pygame.K_RETURN, pygame.K_SPACE):
                scenes = self.CS_SCENES
                # Advance to next scene
                self._cs_idx += 1
                self._cs_t = 0.0
                self._cs_chars = 0.0
                if self._cs_idx >= len(scenes):
                    self.chapter = 0
                    self.state = self.ST_CHAPTER
                if SFX: SFX.play('ui', 0.3)
            return

        # ── Title ─────────────────────────────────────────────────────────────
        if self.state == self.ST_TITLE:
            if k == pygame.K_RETURN:
                self._init_cutscene()
                self.state = self.ST_CUTSCENE
                if SFX: SFX.play('ui')
            elif k == pygame.K_l: self._load()
            elif k == pygame.K_ESCAPE: return 'quit'
            return

        # ── Chapter card ──────────────────────────────────────────────────────
        if self.state == self.ST_CHAPTER:
            if k in (pygame.K_RETURN, pygame.K_SPACE):
                self.state = self.ST_PLAY
                pygame.event.set_grab(True); pygame.mouse.set_visible(False)
                pygame.mouse.get_rel()
                if SFX and not self.ambience_started:
                    self.ambience_chan = SFX.play('ambience', 0.35, loop=-1)
                    self.ambience_started = True
                if SFX: SFX.play('transition', 0.5)
            return

        # ── Death / End ───────────────────────────────────────────────────────
        if self.state in (self.ST_DEATH, self.ST_END):
            if k == pygame.K_RETURN: return 'restart'
            return

        # ── Pause ─────────────────────────────────────────────────────────────
        if self.state == self.ST_PAUSE:
            if k == pygame.K_RETURN:
                self.state = self.ST_PLAY
                pygame.event.set_grab(True); pygame.mouse.set_visible(False)
                pygame.mouse.get_rel()
            elif k == pygame.K_ESCAPE:
                self.state = self.ST_TITLE
                pygame.event.set_grab(False); pygame.mouse.set_visible(True)
                if SFX: SFX.stop_all()
                self.ambience_started = False
            return

        # ── Overlay screens ───────────────────────────────────────────────────
        if self.state in (self.ST_INV, self.ST_JOURNAL, self.ST_OBJ, self.ST_FULLMAP):
            if k in (pygame.K_TAB, pygame.K_j, pygame.K_o, pygame.K_m, pygame.K_ESCAPE, pygame.K_RETURN):
                self._back_to_play()
            elif k == pygame.K_r and self.state == self.ST_INV:
                msg = self.player.use_consumable()
                if msg: self.hud.push(msg)
                else:   self.hud.push("No consumables in inventory.")
            return

        if self.state == self.ST_CORNERSTONE:
            self._back_to_play(); return

        # ── Puzzle ────────────────────────────────────────────────────────────
        if self.state == self.ST_PUZZLE:
            if k == pygame.K_ESCAPE:
                self.state = self.ST_PLAY; self.active_puzzle = None; self.puzzle_input = ''
                self._back_to_play()
            elif k == pygame.K_RETURN:
                self._check_puzzle()
            elif k == pygame.K_BACKSPACE:
                self.puzzle_input = self.puzzle_input[:-1]
                if SFX: SFX.play('ui', 0.4)
            elif ev.unicode in '0123456789' and len(self.puzzle_input) < 4:
                self.puzzle_input += ev.unicode
                if SFX: SFX.play('ui', 0.4)
            return

        # ── Play ──────────────────────────────────────────────────────────────
        if self.state == self.ST_PLAY:
            if k == pygame.K_ESCAPE:
                self.state = self.ST_PAUSE
                pygame.event.set_grab(False); pygame.mouse.set_visible(True)
            elif k == pygame.K_TAB:
                self.state = self.ST_INV
                pygame.event.set_grab(False); pygame.mouse.set_visible(True)
            elif k == pygame.K_j:
                self.state = self.ST_JOURNAL
                pygame.event.set_grab(False); pygame.mouse.set_visible(True)
            elif k == pygame.K_o:
                self.state = self.ST_OBJ
                pygame.event.set_grab(False); pygame.mouse.set_visible(True)
            elif k == pygame.K_m:
                self.state = self.ST_FULLMAP
                pygame.event.set_grab(False); pygame.mouse.set_visible(True)
            elif k == pygame.K_f:
                self.player.flashlight = 1 - self.player.flashlight
                if SFX: SFX.play('click', 0.7)
                self.hud.push("Flashlight " + ("ON" if self.player.flashlight else "OFF"))
            elif k == pygame.K_e:
                self._interact()
            elif k == pygame.K_r:
                msg = self.player.use_consumable()
                if msg: self.hud.push(msg)
                else:   self.hud.push("No consumables. Check inventory (TAB).")
            elif k == pygame.K_h:
                # Toggle hard mode — disables minimap when ON
                self.hard_mode = not self.hard_mode
                self.hud.hard_mode = self.hard_mode
                label = "HARD MODE: Map disabled" if self.hard_mode else "Map re-enabled"
                self.hud.push(label)
                if SFX: SFX.play('click', 0.5)
        return None

    def _back_to_play(self):
        self.state = self.ST_PLAY
        pygame.event.set_grab(True); pygame.mouse.set_visible(False)
        pygame.mouse.get_rel()

    # ──────────────────────────────────────────────────────────────────────────
    def _save(self):
        try:
            data = {
                'player': self.player.to_dict(),
                'zones': {k: z.to_dict() for k, z in self.zones.items()},
                'current_zone': self.current_zone,
                'chapter': self.chapter,
            }
            with open(SAVE_FILE, 'w') as f: json.dump(data, f)
            self.hud.push("Game saved.")
        except Exception as e:
            self.hud.push(f"Save failed: {e}")

    def _load(self):
        if not os.path.exists(SAVE_FILE):
            self.hud.push("No save file found."); return
        try:
            with open(SAVE_FILE) as f: data = json.load(f)
            self.player = Player.from_dict(data['player'])
            for k, z in self.zones.items():
                if k in data['zones']: z.from_dict(data['zones'][k])
            self.current_zone = data['current_zone']
            self.chapter = data['chapter']
            self.entities = self._make_entities(self.chapter)
            self._rebuild_sprites()
            self._update_objective()
            self.state = self.ST_PLAY
            pygame.event.set_grab(True); pygame.mouse.set_visible(False)
            pygame.mouse.get_rel()
            if SFX and not self.ambience_started:
                self.ambience_chan = SFX.play('ambience', 0.35, loop=-1)
                self.ambience_started = True
            self.hud.push("Game loaded.")
        except Exception as e:
            self.hud.push(f"Load failed: {e}")

    # ──────────────────────────────────────────────────────────────────────────
    def _update(self, dt):
        if self.state == self.ST_CUTSCENE:
            self._update_cutscene(dt)
            return
        if self.state != self.ST_PLAY: return
        p = self.player
        zone = self.zones[self.current_zone]
        grid = zone.grid

        # ── Mouse / keyboard look ─────────────────────────────────────────────
        if pygame.event.get_grab():
            mx, my = pygame.mouse.get_rel()
            if abs(mx) > 0: p.angle += mx * 0.003
            if abs(my) > 0: p.pitch = max(-120, min(120, p.pitch - my * 0.5))

        keys = pygame.key.get_pressed()
        if keys[pygame.K_q]: p.pitch = max(-120, p.pitch - 3)
        if keys[pygame.K_z]: p.pitch = min(120,  p.pitch + 3)
        if not (keys[pygame.K_q] or keys[pygame.K_z]):
            p.pitch *= (1.0 - dt * 0.8)
            if abs(p.pitch) < 0.5: p.pitch = 0.0

        if p.sanity < 40:
            sway = (40 - p.sanity) / 40 * 18
            p.pitch += math.sin(time.time() * 1.7) * sway * dt * 2

        # ── Movement ──────────────────────────────────────────────────────────
        sprint = (keys[pygame.K_LSHIFT] or keys[pygame.K_RSHIFT]) and p.stamina > 5
        crouch = keys[pygame.K_LCTRL] or keys[pygame.K_RCTRL]
        speed = MOVE_SPEED
        if sprint: speed *= SPRINT_MULT
        if crouch: speed *= CROUCH_MULT

        rot = 0.0
        if keys[pygame.K_LEFT]: rot -= ROT_SPEED
        if keys[pygame.K_RIGHT]: rot += ROT_SPEED
        p.angle += rot

        dx = dy = 0.0
        if keys[pygame.K_w] or keys[pygame.K_UP]:
            dx += math.cos(p.angle) * speed; dy += math.sin(p.angle) * speed
        if keys[pygame.K_s] or keys[pygame.K_DOWN]:
            dx -= math.cos(p.angle) * speed; dy -= math.sin(p.angle) * speed
        if keys[pygame.K_a]:
            dx += math.cos(p.angle - math.pi/2) * speed
            dy += math.sin(p.angle - math.pi/2) * speed
        if keys[pygame.K_d]:
            dx += math.cos(p.angle + math.pi/2) * speed
            dy += math.sin(p.angle + math.pi/2) * speed

        moved = abs(dx) > 0.001 or abs(dy) > 0.001
        if moved:
            p.move(grid, dx, dy, self.furn_solid.get(self.current_zone, set()))
            p.noise = min(100, p.noise + (40 if sprint else (5 if crouch else 15)) * dt)
            p.step_timer -= dt
            if p.step_timer <= 0:
                p.step_timer = 0.32 if sprint else (0.6 if crouch else 0.42)
                if SFX: SFX.play('step_run' if sprint else 'step', 0.3 if crouch else 0.6)

        p.noise = max(0, p.noise - 20 * dt)

        if sprint: p.stamina = max(0, p.stamina - 20 * dt)
        else:      p.stamina = min(100, p.stamina + 8 * dt)

        self.interact_cd = max(0, self.interact_cd - dt)
        self.hud.interact_hint = self._get_hint()

        # ── Entities ──────────────────────────────────────────────────────────
        any_near = False; any_close = False
        for e in self.entities:
            e.update(dt, p, grid, self.current_zone)
            if e.zone == self.current_zone:
                d = e.dist(p)
                if d < 1.4:
                    any_near = True
                    now = time.time()
                    if now - e.last_jumpscare > 5.0:
                        e.last_jumpscare = now
                        self._trigger_jumpscare(e.kind)
                    p.health = max(0, p.health - e.hp_dmg * dt)
                if d < 6: any_close = True

        # Phantom aura at medium range
        for e in self.entities:
            if e.zone == self.current_zone and e.kind == 'phantom':
                d = e.dist(p)
                if d < 4:
                    p.sanity = max(0, p.sanity - (4 - d) * 5 * dt)

        # Stalker fear warning — red screen edges when stalker surges behind player
        self._stalker_fear_warning = False
        for e in self.entities:
            if e.zone == self.current_zone and e.kind == 'stalker' and e.state == 'hunt':
                d = e.dist(p)
                if d < 8:
                    angle_to_stalker = math.atan2(e.y - p.y, e.x - p.x)
                    ang_diff = abs(((angle_to_stalker - p.angle + math.pi) % (math.pi * 2)) - math.pi)
                    if ang_diff > math.radians(100):
                        self._stalker_fear_warning = True
                        break

        if any_near:
            p.sanity = max(0, p.sanity - 25 * dt)
        elif not p.flashlight:
            p.sanity = max(0, p.sanity - 3 * dt)
        else:
            p.sanity = min(100, p.sanity + 4.0 * dt)

        # Heartbeat
        if any_close:
            if not self.heartbeat_chan or not self.heartbeat_chan.get_busy():
                if SFX: self.heartbeat_chan = SFX.play('heartbeat', 0.7 if any_near else 0.4)
        else:
            if self.heartbeat_chan and self.heartbeat_chan.get_busy():
                self.heartbeat_chan.stop()

        # Horror proximity: ritual circles
        for sp in self.sprites.get(self.current_zone, []):
            if sp.interact in ('ritual',):
                d = math.hypot(sp.x - p.x, sp.y - p.y)
                if d < 2.0:
                    p.sanity = max(0, p.sanity - (2.0 - d) * 2.0 * dt)

        # Flashlight
        self.flicker = max(0, self.flicker - dt * 3)
        self.renderer.update_flashlight(dt, bool(p.flashlight), self.flicker, p.sanity)

        # Jumpscare cooldown
        if self.jumpscare_active:
            self.jumpscare_t -= dt
            if self.jumpscare_t <= 0: self.jumpscare_active = False

        # Text timers
        if self.wall_text_t > 0:
            self.wall_text_t -= dt
            if self.wall_text_t <= 0: self.wall_text = None
        if self.whisper_t > 0:
            self.whisper_t -= dt
            if self.whisper_t <= 0: self.whisper_text = None

        # Horror events
        self.event_t -= dt
        if self.event_t <= 0:
            self.event_t = random.uniform(18, 40)
            self._trigger_event()

        self.hud.update(dt)

        # ── Win / lose ────────────────────────────────────────────────────────
        if p.health <= 0:
            self.state = self.ST_DEATH
            if SFX: SFX.stop_all()

        if p.sanity <= 0 and self.chapter < 3:
            self.good_ending = False; self.state = self.ST_END
            if SFX: SFX.stop_all()

        # Garden escape condition
        if self.current_zone == 'outside' and 'key_exit' in p.inventory:
            # Gate is roughly at x~14-16, y~4-5
            if 10 < p.x < 20 and 2 < p.y < 6:
                self.good_ending = True; self.state = self.ST_END
                if SFX: SFX.play('chime', 0.9); SFX.stop_all()

    # ──────────────────────────────────────────────────────────────────────────
    def _get_hint(self):
        """Return interact hint string for the crosshair."""
        p = self.player
        zone = self.zones[self.current_zone]
        grid = zone.grid; rows = len(grid)

        # ── Stair/portal markers ──────────────────────────────────────────────
        px_i, py_i = int(p.x), int(p.y)
        for (mx, my), mc in zone.markers.items():
            if abs(mx - px_i) <= 1 and abs(my - py_i) <= 1:
                key = (self.current_zone, mc)
                if key in STAIR_DEFS:
                    _, _, _, _, _, req_key, label = STAIR_DEFS[key]
                    if req_key and req_key not in p.inventory:
                        iname = ITEMS.get(req_key, {}).get('name', req_key)
                        return f"[Locked — need {iname}]"
                    return label

        # ── Tile ahead ────────────────────────────────────────────────────────
        fx = int(p.x + math.cos(p.angle) * 1.3)
        fy = int(p.y + math.sin(p.angle) * 1.3)
        if 0 <= fy < rows and 0 <= fx < len(grid[fy]):
            tile = grid[fy][fx]
            if tile == DOOR:     return "Open Door"
            if tile == LOCKED_DOOR: return "Locked Door"
            if tile == BOOKCASE: return "Examine Bookcase"
            if tile == MIRROR:   return "Look in Mirror"
            if tile == PAINTING: return "Examine Painting"
            if tile == WINDOW:   return "Look Outside"

        # ── Furniture ahead ───────────────────────────────────────────────────
        best_d = 2.0; best_hint = None
        for sp in self.sprites.get(self.current_zone, []):
            if sp.interact is None: continue
            ddx = sp.x - p.x; ddy = sp.y - p.y
            d = math.hypot(ddx, ddy)
            dot = ddx * math.cos(p.angle) + ddy * math.sin(p.angle)
            if d < best_d and dot > 0:
                best_d = d
                if sp.interact == 'cornerstone':
                    zone_tag = self.current_zone
                    best_hint = "Examine Cornerstone — puzzle clue!"
                elif sp.interact == 'puzzle':
                    pid = f"{self.current_zone}_panel"
                    if pid in self.player.puzzles_solved:
                        best_hint = "Puzzle Panel (already solved)"
                    else:
                        best_hint = "Use Puzzle Panel"
                elif sp.interact == 'keystand':
                    rewards = {'ground':'key_second','second':'key_third','third':'key_exit'}
                    rid = rewards.get(self.current_zone)
                    if rid and not self.player.has_item(rid):
                        best_hint = f"Take {ITEMS.get(rid,{}).get('name','Key')}"
                elif sp.interact == 'ritual':      best_hint = "A ritual circle — don't step inside."
                elif sp.interact == 'gravestone':  best_hint = "Read gravestone"
                elif sp.interact == 'blood':       best_hint = "A pool of blood"
        if best_hint: return best_hint

        # ── Nearby items ──────────────────────────────────────────────────────
        for (ix, iy), iid in zone.items.items():
            ddx = (ix + 0.5) - p.x; ddy = (iy + 0.5) - p.y
            d = math.hypot(ddx, ddy)
            dot = ddx * math.cos(p.angle) + ddy * math.sin(p.angle)
            if d < 1.8 and dot > -0.3:
                item = ITEMS.get(iid, {})
                prefix = "Read & collect" if iid.startswith('note_') else "Pick up"
                return f"{prefix}: {item.get('name', iid)}"

        return None

    # ──────────────────────────────────────────────────────────────────────────
    def _interact(self):
        if self.interact_cd > 0: return
        self.interact_cd = 0.5
        p = self.player
        zone = self.zones[self.current_zone]
        grid = zone.grid; rows = len(grid)
        p.noise = min(100, p.noise + 12)

        # ── Stair / portal ────────────────────────────────────────────────────
        px_i, py_i = int(p.x), int(p.y)
        for (mx, my), mc in zone.markers.items():
            if abs(mx - px_i) <= 1 and abs(my - py_i) <= 1:
                key = (self.current_zone, mc)
                if key not in STAIR_DEFS: continue
                dst_zone, dst_mc, sx, sy, sa, req_key, label = STAIR_DEFS[key]
                if req_key and req_key not in p.inventory:
                    iname = ITEMS.get(req_key, {}).get('name', req_key)
                    self.hud.push(f"The way is locked. You need: {iname}")
                    if SFX: SFX.play('locked', 0.7)
                    return
                # Travel
                self.current_zone = dst_zone
                p.x = sx; p.y = sy; p.angle = sa
                if SFX: SFX.play('transition', 0.6)
                self.hud.push(f"► {ZONE_NAMES.get(dst_zone, dst_zone)}")
                self.interact_cd = 1.5
                pygame.mouse.get_rel()
                self._check_chapter()
                return

        # ── Tile ahead ────────────────────────────────────────────────────────
        fx = int(p.x + math.cos(p.angle) * 1.3)
        fy = int(p.y + math.sin(p.angle) * 1.3)
        if 0 <= fy < rows and 0 <= fx < len(grid[fy]):
            tile = grid[fy][fx]
            if tile == DOOR:
                zone.open_door(fx, fy)
                if SFX: SFX.play('door', 0.8)
                msgs = ["The door groans open.", "The lock turns with a grinding sound.", "Cold air rushes through."]
                self.hud.push(random.choice(msgs))
                return
            if tile == LOCKED_DOOR:
                if SFX: SFX.play('locked', 0.7)
                self.hud.push("Locked. Find the right key.")
                return
            interactions = {
                BOOKCASE: ["The books are all blank inside.", "One book: 'A Complete History of You.'", "A book falls — pages are photographs of you asleep."],
                MIRROR:   ["Your reflection blinks when you don't.", "For a moment it shows a different room.", "You see someone standing behind you. Nothing is there."],
                PAINTING: ["The eyes in the portrait have been removed.", "The sky in the painting is the wrong colour.", "'SHE SAW YOU' is written across the canvas."],
                WINDOW:   ["The glass is too thick to break.", "Outside: the same grounds, but the sky is inverted.", "You see Elara standing in the garden — and also right behind you."],
            }
            if tile in interactions:
                self.hud.push(random.choice(interactions[tile]))
                if SFX: SFX.play('whisper', 0.4)
                return

        # ── Furniture interact ────────────────────────────────────────────────
        best_sp = None; best_d = 2.0
        for sp in self.sprites.get(self.current_zone, []):
            if sp.interact is None: continue
            ddx = sp.x - p.x; ddy = sp.y - p.y
            d = math.hypot(ddx, ddy)
            dot = ddx * math.cos(p.angle) + ddy * math.sin(p.angle)
            if d < best_d and dot > 0:
                best_d = d; best_sp = sp

        if best_sp:
            it = best_sp.interact
            if it == 'cornerstone':
                self.state = self.ST_CORNERSTONE
                pygame.event.set_grab(False); pygame.mouse.set_visible(True)
                if SFX: SFX.play('note', 0.6)
                return

            if it == 'puzzle':
                pid = f"{self.current_zone}_panel"
                if pid in p.puzzles_solved:
                    self.hud.push("This panel is already solved.")
                    return
                self.active_puzzle = pid; self.puzzle_input = ''
                self.state = self.ST_PUZZLE
                pygame.event.set_grab(False); pygame.mouse.set_visible(True)
                if SFX: SFX.play('ui', 0.6)
                return

            if it == 'keystand':
                rewards = {'ground': 'key_second', 'second': 'key_third', 'third': 'key_exit'}
                rid = rewards.get(self.current_zone)
                if rid and not p.has_item(rid):
                    p.add_item(rid)
                    if SFX: SFX.play('pickup', 0.9)
                    self.hud.banner(f"KEY OBTAINED: {ITEMS[rid]['name']}", 4.0)
                    self.hud.push(ITEMS[rid]['desc'])
                    self.sprites[self.current_zone].remove(best_sp)
                    self.furn_solid[self.current_zone].discard((int(best_sp.x), int(best_sp.y)))
                    self._update_objective()
                return

            if it == 'ritual':
                self.hud.push("A circle drawn in something dark. The runes are still wet.")
                p.sanity = max(0, p.sanity - 8)
                self.flicker = 0.8
                if SFX: SFX.play('growl', 0.5)
                return
            if it == 'gravestone':
                self.hud.push("VOSS — 1923. 'He never truly left the house.'")
                if SFX: SFX.play('chime', 0.4)
                return
            if it == 'blood':
                self.hud.push("Still fresh. You back away.")
                return

        # ── Item pickup ───────────────────────────────────────────────────────
        best_iid = None; best_ik = None; bd = 999.0
        for (ix, iy), iid in list(zone.items.items()):
            ddx = (ix + 0.5) - p.x; ddy = (iy + 0.5) - p.y
            d = math.hypot(ddx, ddy)
            dot = ddx * math.cos(p.angle) + ddy * math.sin(p.angle)
            if d < 1.8 and dot > -0.3 and d < bd:
                bd = d; best_iid = iid; best_ik = (ix, iy)

        if best_iid:
            zone.items.pop(best_ik, None)
            it = ITEMS.get(best_iid, {})
            p.add_item(best_iid)
            if best_iid.startswith('note_'):
                p.notes_collected.add(best_iid)
                if SFX: SFX.play('note', 0.8)
                self.hud.banner(f"NOTE ({len(p.notes_collected)}/11): {it.get('name','?')}", 3.0)
                self.hud.push("Read it in your Journal [J]")
            else:
                if SFX: SFX.play('pickup', 0.7)
            self.hud.push(f"Picked up: {it.get('name', best_iid)}")
            self._rebuild_items()
            self._update_objective()
            self._check_chapter()

    # ──────────────────────────────────────────────────────────────────────────
    def _check_puzzle(self):
        pid = self.active_puzzle
        puz = PUZZLES.get(pid, {})
        if self.puzzle_input == puz.get('code', ''):
            self.player.puzzles_solved.add(pid)
            if SFX: SFX.play('solve', 0.9)
            self.hud.push(puz.get('reward_msg', 'The panel opens.'))
            self.hud.banner("PUZZLE SOLVED!", 3.0)
            # Spawn keystand next to the solved panel
            for sp in self.sprites.get(self.current_zone, []):
                if sp.interact == 'puzzle':
                    kx = int(sp.x) + 1; ky = int(sp.y)
                    surf = FURN_GENS['keystand'](int(kx * 31 + ky * 17))
                    fs = FurnitureSprite(kx, ky, surf, 'keystand',
                                        h_scale=0.55, solid=True, interact='keystand')
                    self.sprites[self.current_zone].append(fs)
                    self.furn_solid[self.current_zone].add((kx, ky))
                    break
            self.state = self.ST_PLAY; self.active_puzzle = None; self.puzzle_input = ''
            pygame.event.set_grab(True); pygame.mouse.set_visible(False)
            pygame.mouse.get_rel()
            self._update_objective()
        else:
            if SFX: SFX.play('locked', 0.6)
            self.hud.push("Wrong code. The mechanism holds.")
            self.player.noise = min(100, self.player.noise + 20)
            self.puzzle_input = ''

    def _check_chapter(self):
        p = self.player
        prev = self.chapter
        if self.chapter == 0 and self.current_zone == 'second':
            self.chapter = 1
        elif self.chapter == 1 and self.current_zone == 'third':
            self.chapter = 2
        elif self.chapter == 2 and self.current_zone == 'outside':
            self.chapter = 3
        if self.chapter != prev:
            self.entities = self._make_entities(self.chapter)
            self.state = self.ST_CHAPTER
            pygame.event.set_grab(False); pygame.mouse.set_visible(True)
            if SFX: SFX.play('transition', 0.7)

    # ──────────────────────────────────────────────────────────────────────────
    def _trigger_jumpscare(self, kind='stalker'):
        self.jumpscare_active = True
        self.jumpscare_t = 0.25
        self.jumpscare_kind = kind
        self.flicker = 2.0
        if SFX:
            SFX.play('jumpscare', 1.0)
            if kind == 'brute':   SFX.play('stomp', 0.8)
            elif kind == 'crawler': SFX.play('skitter', 0.7)
        msgs = {
            'stalker':  "IT'S BEHIND YOU.",
            'wraith':   "THE WRAITH PASSES THROUGH YOU.",
            'watcher':  "IT SAW YOU.",
            'crawler':  "SOMETHING WAS UNDER YOUR FEET.",
            'phantom':  "IT WAS NEVER REALLY THERE.",
            'brute':    "IT HIT YOU.",
        }
        self.hud.banner(msgs.get(kind, "IT FOUND YOU."), 2.0)
        self.player.sanity = max(0, self.player.sanity - 15)

    def _trigger_event(self):
        roll = random.random()
        if roll < 0.20:
            self.flicker = 0.5 + random.random() * 0.9
            if SFX: SFX.play('whisper', 0.4)
        elif roll < 0.38:
            self.whisper_text = random.choice(WHISPERS)
            self.whisper_t = 3.5
            if SFX: SFX.play('whisper', 0.5)
        elif roll < 0.52:
            self.wall_text = random.choice(WALL_WRITINGS)
            self.wall_text_t = 5.0
            if SFX: SFX.play('growl', 0.3)
        elif roll < 0.65:
            # Watcher screams, alerting nearby entities
            for e in self.entities:
                if e.zone == self.current_zone and e.kind == 'watcher':
                    if SFX: SFX.play('scream', 0.6)
                    break
        elif roll < 0.80:
            self.flicker = 1.2
            if SFX: SFX.play('heartbeat', 0.6)
        # else: quiet

    # ──────────────────────────────────────────────────────────────────────────
    def _draw_item_glows(self):
        """Project-space pulsing glow drawn at each pickable item's screen position."""
        p = self.player
        zone = self.zones[self.current_zone]
        t = time.time()
        # Two-layer pulse: slow breathe + fast flicker
        pulse = 0.55 + 0.45 * math.sin(t * 2.8)
        scr = self.screen

        for (ix, iy), iid in zone.items.items():
            # World-space position (centre of tile)
            wx = ix + 0.5;  wy = iy + 0.5
            dx = wx - p.x;  dy = wy - p.y
            dist = math.hypot(dx, dy)
            if dist < 0.3 or dist > 12: continue

            # Angle from player
            sa = math.atan2(dy, dx)
            ad = sa - p.angle
            while ad >  math.pi: ad -= math.pi * 2
            while ad < -math.pi: ad += math.pi * 2
            if abs(ad) > HALF_FOV + 0.15: continue

            # Screen X
            scx = int((ad / FOV + 0.5) * WIDTH)

            # Screen Y: sprite bottom sits on floor_y
            pitch = int(getattr(p, 'pitch', 0))
            base_h = max(1, int(DIST / dist))
            floor_y = HALF_H + pitch + base_h // 2
            # item h_scale is ~0.16-0.20; centre glow at mid-height of item
            item_h = max(4, int(base_h * 0.18))
            item_mid_y = floor_y - item_h // 2

            # Occlusion: skip if wall is in front
            ri = max(0, min(NUM_RAYS - 1, scx // SCALE))
            if self.renderer.zbuf[ri] < dist * 0.9:
                continue

            # Glow colour by item type
            if iid.startswith('key_'):
                gc = (255, 230, 60)
            elif iid.startswith('note_'):
                gc = (255, 180, 40)
            elif iid in ('remedy', 'bandage'):
                gc = (60, 230, 100)
            else:
                gc = (220, 160, 60)

            # Distance-based radius (closer = bigger glow on screen)
            base_r = max(6, int(28 / dist))
            r_outer = int(base_r * (1.0 + 0.4 * pulse))
            r_inner = max(3, int(base_r * 0.45))

            # Draw layered glow circles (SRCALPHA surface for each layer)
            for radius, alpha_scale in (
                (r_outer,      0.18),
                (r_outer * 2 // 3, 0.28),
                (r_inner,      0.55),
            ):
                if radius < 2: continue
                gs = pygame.Surface((radius * 2 + 2, radius * 2 + 2), pygame.SRCALPHA)
                a = int(min(220, alpha_scale * 255 * pulse))
                pygame.draw.circle(gs, (*gc, a), (radius + 1, radius + 1), radius)
                gx = scx - radius - 1
                gy = item_mid_y - radius - 1
                scr.blit(gs, (gx, gy))

    def _draw(self):
        scr = self.screen; scr.fill(C_BLACK)

        if self.state == self.ST_TITLE:
            self.screens.title(); return
        if self.state == self.ST_CUTSCENE:
            self._draw_cutscene(); return
        if self.state == self.ST_CHAPTER:
            self.screens.chapter(self.chapter); return
        if self.state == self.ST_DEATH:
            self.screens.death(); return
        if self.state == self.ST_END:
            self.screens.ending(self.good_ending); return

        # ── 3D world ──────────────────────────────────────────────────────────
        self.renderer.draw_floor_ceil(self.player.pitch)
        self.renderer.cast_rays(self.player, self.zones[self.current_zone])

        sprites = list(self.sprites.get(self.current_zone, []))
        # Add entity sprites
        ENTITY_COLORS = {
            'stalker': (180,10,10), 'wraith': (80,80,200),
            'watcher': (200,180,10), 'crawler': (100,80,10),
            'phantom': (160,0,160), 'brute': (220,60,10),
            'scissors': (80,140,120),
        }
        for e in self.entities:
            if e.zone != self.current_zone: continue
            base_col = ENTITY_COLORS.get(e.kind, (100,5,5))
            col = base_col if e.state == 'hunt' else tuple(c // 2 for c in base_col)
            espr = Sprite(int(e.x), int(e.y), col, e.kind)
            espr.x = e.x; espr.y = e.y
            # Scissors: pick directional frame each frame based on viewing angle
            if e.kind == 'scissors':
                dir_surf = get_scissors_surf(
                    e.angle,
                    self.player.x, self.player.y,
                    e.x, e.y
                )
                # dir_surf is None only if PNG files are missing; fall back to procedural
                espr.surf = dir_surf if dir_surf is not None else gen_entity_sprite('scissors')
            else:
                espr.surf = e.surf
            espr.h_scale = 0.6 if e.kind == 'crawler' else 1.0
            espr.y_off = 0.0
            sprites.append(espr)

        self.renderer.draw_sprites(self.player, sprites)
        self._draw_item_glows()
        self.renderer.draw_flashlight_overlay()

        # ── HUD ───────────────────────────────────────────────────────────────
        ch_lbl = CHAPTER_INTROS[min(self.chapter, len(CHAPTER_INTROS)-1)][0]
        self.hud.draw(self.player, self.current_zone, ch_lbl)

        if self.state == self.ST_PLAY:
            # Update fog-of-war exploration each frame before drawing
            self.hud.update_exploration(self.current_zone, self.player.x, self.player.y)
            self.hud.draw_minimap(self.player, self.zones[self.current_zone],
                                  self.entities, self.current_zone,
                                  self.furn_solid.get(self.current_zone))

        # ── Horror text overlays ──────────────────────────────────────────────
        W, H = WIDTH, HEIGHT
        if self.whisper_text and self.whisper_t > 0:
            a = min(200, int(self.whisper_t * 80))
            wt = self.fonts['med'].render(self.whisper_text, True, C_DRED)
            wt.set_alpha(a)
            scr.blit(wt, (W//2 - wt.get_width()//2, H//4))

        if self.wall_text and self.wall_text_t > 0:
            a = min(180, int(self.wall_text_t * 40))
            ww = self.fonts['large'].render(self.wall_text, True, C_BLOOD)
            ww.set_alpha(a)
            scr.blit(ww, (W//2 - ww.get_width()//2, H//2 - 30))

        # ── Overlay screens ───────────────────────────────────────────────────
        if self.state == self.ST_INV:
            self.screens.inventory(self.player)
        elif self.state == self.ST_JOURNAL:
            self.screens.journal(self.player)
        elif self.state == self.ST_OBJ:
            self.screens.objectives(self.player, self.current_zone, self.chapter)
        elif self.state == self.ST_PAUSE:
            self.screens.pause()
        elif self.state == self.ST_PUZZLE:
            self.screens.puzzle(self.active_puzzle, self.puzzle_input)
        elif self.state == self.ST_CORNERSTONE:
            self.screens.cornerstone(self.current_zone)
        elif self.state == self.ST_FULLMAP:
            self.screens.full_map(self.zones[self.current_zone],
                                  self.player, self.entities, self.current_zone)

        # ── Stalker fear warning — pulsing red edges when it's surging behind you ──
        if getattr(self, '_stalker_fear_warning', False):
            pulse = 0.5 + 0.5 * math.sin(time.time() * 6.0)
            fw = pygame.Surface((W, H), pygame.SRCALPHA)
            edge = int(pulse * 90)
            # left / right bars
            for ex in range(0, min(80, W // 6)):
                a = max(0, edge - ex * 2)
                pygame.draw.line(fw, (160, 0, 0, a), (ex, 0), (ex, H))
                pygame.draw.line(fw, (160, 0, 0, a), (W - 1 - ex, 0), (W - 1 - ex, H))
            # top / bottom bars
            for ey in range(0, min(50, H // 8)):
                a = max(0, edge - ey * 3)
                pygame.draw.line(fw, (160, 0, 0, a), (0, ey), (W, ey))
                pygame.draw.line(fw, (160, 0, 0, a), (0, H - 1 - ey), (W, H - 1 - ey))
            scr.blit(fw, (0, 0))

        # ── Jumpscare overlay ─────────────────────────────────────────────────
        if self.jumpscare_active and self.jumpscare_t > 0:
            t = self.jumpscare_t / 0.25
            js = pygame.Surface((W, H), pygame.SRCALPHA)
            js.fill((180, 0, 0, int(t * 200)))
            scr.blit(js, (0, 0))
            for e in self.entities:
                if e.kind == self.jumpscare_kind:
                    # For scissors use front-facing frame (index 0)
                    if e.kind == 'scissors':
                        frames = _load_scissors_frames()
                        surf = frames[0] if frames else gen_entity_sprite('scissors')
                    else:
                        surf = e.surf
                    if surf:
                        scale = int(200 + t * 300)
                        big = pygame.transform.scale(surf, (scale, scale * 2))
                        big.set_alpha(int(t * 255))
                        scr.blit(big, (W//2 - scale//2, H//2 - scale))
                    break


if __name__ == '__main__':
    Game().run()
