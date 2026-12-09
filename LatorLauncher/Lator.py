import os, json, queue, re, shutil, subprocess, sys, threading, time, platform
import tkinter as tk

# Strips terminal control sequences from a child's output before it is drawn.
ANSI = re.compile(r'\x1b\[[0-9;?]*[ -/]*[@-~]')
from tkinter import filedialog, messagebox
try:
    from PIL import Image, ImageTk
except Exception:
    Image = None; ImageTk = None

def resource_path(name):
    base = getattr(sys, '_MEIPASS', None)
    if base:
        p = os.path.join(base, name)
        if os.path.isfile(p): return p
    for cand in (os.path.join(os.path.dirname(os.path.abspath(__file__)), name), os.path.join(TRIAL, name), os.path.join(os.getcwd(), name)):
        if os.path.isfile(cand): return cand
    return os.path.join(TRIAL, name)

# Portable paths: nothing is tied to one user's name. Everything is
# built from the profile of whoever runs Lator.exe.
HOME = os.path.expanduser('~')
DOWNLOADS = os.path.join(HOME, 'Downloads')
LOCALAPPDATA = os.environ.get('LOCALAPPDATA') or os.path.join(HOME, 'AppData', 'Local')
TRIAL = os.path.join(LOCALAPPDATA, 'Lator')  # per-user cache / data / logs / input live here
REPO = TRIAL
BACKUP_NAME = 'victory-trial-clean-backup-20261205'
GAME_EXE = 'game_scarlett_master.exe'

def default_game_folder():
    cand = os.path.join(DOWNLOADS, 'GTA6.Xbox.v1.0.2.1-CYBERLEEK')
    if os.path.isfile(os.path.join(cand, GAME_EXE)): return cand
    try:
        for name in sorted(os.listdir(DOWNLOADS)):
            p = os.path.join(DOWNLOADS, name)
            if os.path.isdir(p) and os.path.isfile(os.path.join(p, GAME_EXE)): return p
    except Exception: pass
    return cand

def find_victory():
    # victory.exe is bundled inside Lator.exe (PyInstaller --add-data),
    # so resource_path finds it in sys._MEIPASS for every user. The
    # Downloads fallback only serves the developer's own source tree.
    for cand in (resource_path('victory.exe'),
                 os.path.join(os.path.dirname(os.path.abspath(sys.argv[0])), 'victory.exe'),
                 os.path.join(DOWNLOADS, 'victory-trial', 'victory-corgi', 'target', 'release', 'victory.exe')):
        if cand and os.path.isfile(cand): return cand
    return resource_path('victory.exe')

def replace_shaders_folder():
    # victory-corgi's own compiled shader replacements (`shaders\\replace`):
    # always-named programs run with our code in place of the translation's.
    # Only a folder that holds compiled containers is handed over; HLSL with
    # no .dxil beside it would only make the runtime log that it found none.
    roots = [os.path.dirname(os.path.abspath(sys.argv[0])),
             os.path.join(DOWNLOADS, 'victory-trial', 'victory-corgi'),
             os.path.join(DOWNLOADS, 'victory-trial')]
    for root in roots:
        for rel in (os.path.join('shaders', 'replace'), 'shader-replace'):
            p = os.path.join(root, rel)
            try:
                if os.path.isdir(p) and any(n.lower().endswith('.dxil') for n in os.listdir(p)):
                    return p
            except Exception:
                pass
    return ''


def warm_cache(kind):
    # The runtime's first runs are only playable once its shader / pipeline
    # cache is warm (cold, draws stall on shader translation while audio
    # keeps playing). Reuse an existing warm cache when one is reachable:
    # the victory-trial cache (the working start-lator.ps1 setup) first,
    # then one kept beside Lator.exe. Otherwise this user's own Lator
    # folder, which warms up over successive runs.
    base = os.path.join(TRIAL, kind)
    for root in (os.path.join(DOWNLOADS, 'victory-trial'),
                 os.path.dirname(os.path.abspath(sys.argv[0]))):
        cand = os.path.join(root, kind)
        if os.path.isdir(os.path.join(cand, 'shaders')): return cand
    return base
RESOLUTIONS = ('Native (Screen)', '1280x720', '1600x900', '1920x1080', '2560x1440', '3840x2160')
RENDER_SCALES = ('0.30', '0.40', '0.50')

def clamp_render_scale(value):
    try:
        v = float(value)
    except Exception:
        return '0.30'
    if v > 0.50: return '0.50'
    return value if value in RENDER_SCALES else '0.30'

def screen_resolution():
    try:
        import ctypes
        u = ctypes.windll.user32; g = ctypes.windll.gdi32; dc = u.GetDC(None)
        w = int(g.GetDeviceCaps(dc, 118)) if dc else 0; h = int(g.GetDeviceCaps(dc, 119)) if dc else 0
        if dc: u.ReleaseDC(None, dc)
        if not (640 <= w <= 7680 and 360 <= h <= 4320):
            w = int(u.GetSystemMetrics(0)); h = int(u.GetSystemMetrics(1))
        if 640 <= w <= 7680 and 360 <= h <= 4320: return (w, h)
    except Exception: pass
    return (1920, 1080)

def resolve_resolution(value):
    if value and value != RESOLUTIONS[0]:
        try:
            w, h = value.lower().split('x', 1); w = int(w); h = int(h)
            if 640 <= w <= 7680 and 360 <= h <= 4320: return (w, h)
        except Exception: pass
    return screen_resolution()

def resolution_env(value):
    return '%dx%d' % resolve_resolution(value)

def total_ram_gb():
    try:
        import ctypes
        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [('dwLength', ctypes.c_ulong), ('dwMemoryLoad', ctypes.c_ulong),
                        ('ullTotalPhys', ctypes.c_ulonglong), ('ullAvailPhys', ctypes.c_ulonglong),
                        ('ullTotalPageFile', ctypes.c_ulonglong), ('ullAvailPageFile', ctypes.c_ulonglong),
                        ('ullTotalVirtual', ctypes.c_ulonglong), ('ullAvailVirtual', ctypes.c_ulonglong),
                        ('ullAvailExtendedVirtual', ctypes.c_ulonglong)]
        st = MEMORYSTATUSEX(); st.dwLength = ctypes.sizeof(st)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):
            return max(1, int(round(st.ullTotalPhys / float(1024 ** 3))))
    except Exception: pass
    return 8

def cpu_name():
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r'HARDWARE\DESCRIPTION\System\CentralProcessor\0') as k:
            return str(winreg.QueryValueEx(k, 'ProcessorNameString')[0]).strip()
    except Exception: return ''

def gpu_info():
    exe = shutil.which('nvidia-smi')
    if not exe: return ('', 0)
    try:
        flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
        out = subprocess.run([exe, '--query-gpu=name,memory.total', '--format=csv,noheader,nounits'], capture_output=True, text=True, timeout=2, creationflags=flags).stdout.strip().splitlines()
        if out:
            name, _, mem = out[0].rpartition(',')
            return (name.strip(), max(0, int(round(float(mem.strip()) / 1024.0))))
    except Exception: pass
    return ('', 0)

def detect_pc():
    sw, sh = screen_resolution(); gpu, vram = gpu_info(); ram = total_ram_gb(); cores = os.cpu_count() or 4
    if ram >= 24 and cores >= 8 and (vram >= 10 or not vram): tier = 'high'
    elif ram >= 12 and cores >= 6 and (vram >= 6 or not vram): tier = 'mid'
    else: tier = 'low'
    return dict(ram_gb=ram, cores=cores, cpu=cpu_name(), gpu=gpu, vram_gb=vram, screen=(sw, sh), tier=tier)

def tuned_profile(kind, pc):
    # The runtime launches the Series S profile: its render-target pool is
    # sized for the low-spec render size, and scales above 0.50 stop the
    # title at startup on any host GPU. Profiles stay at or under 0.50.
    sw, sh = pc['screen']; tier = pc['tier']; native = RESOLUTIONS[0]
    if kind == 'quality':
        res = native if sw <= 1920 else '1920x1080'
        return dict(resolution=res, max_fps=30, render_scale='0.40' if tier == 'low' else '0.50', preset='Performance', ambient=90, tex_budget=2048 if tier == 'low' else 3072, tex_room=85, card_windows=512, pipe_wait=8)
    if kind == 'fps':
        res = native if sw <= 1280 else '1280x720'
        return dict(resolution=res, max_fps=30 if tier == 'low' else 60, render_scale='0.30', preset='Memory-Safe Balanced', ambient=0, tex_budget=1024 if tier == 'low' else 1536, tex_room=85, card_windows=256 if tier == 'low' else 512, pipe_wait=2)
    # The render scale is the whole of the crispness difference between this
    # profile and Best Quality: at 0.40 the picture is upscaled from three
    # quarters of the pixels and reads soft. Both use the 0.50 cap now, and a
    # low-tier PC keeps 0.40.
    res = native if sw <= 1920 else '1920x1080'
    return dict(resolution=res, max_fps=30, render_scale='0.40' if tier == 'low' else '0.50', preset='Memory-Safe Balanced', ambient=80, tex_budget=2048 if tier == 'low' else 3072, tex_room=85, card_windows=512, pipe_wait=8)

DEF = dict(max_fps=30, display='Fullscreen (F11)', resolution='Native (Screen)', render_scale='0.50', ambient=0.80,
           preset='Memory-Safe Balanced', tex_budget=2048, tex_room=85, card_windows=512,
           card_buffers=1024, pipe_wait=8, mouse_sens=0.06, invert_y=False, capture=False,
                       brightness=1.35, contrast=1.15, saturation=1.40, sharpness=0.70, lift=0.03,
           color_r=1.00, color_g=1.00, color_b=1.00,
           game_folder='')
CFGDIR = os.path.join(os.environ.get('APPDATA') or os.path.join(HOME, 'AppData', 'Roaming'), 'Lator')
CFG = os.path.join(CFGDIR, 'settings.json')

def load():
    s = dict(DEF)
    try:
        with open(CFG) as f: s.update(json.load(f))
    except Exception: pass
    if s.get('resolution') not in RESOLUTIONS: s['resolution'] = DEF['resolution']
    s['render_scale'] = clamp_render_scale(s.get('render_scale'))
    # A saved folder from another PC / another user (or none) falls back
    # to this user's own Downloads.
    if not s.get('game_folder') or not os.path.isdir(s['game_folder']):
        s['game_folder'] = default_game_folder()
    return s

def save(s):
    try:
        if not os.path.isdir(CFGDIR): os.makedirs(CFGDIR)
        with open(CFG, 'w') as f: json.dump(s, f, indent=2)
    except Exception: pass

S = load()
root = tk.Tk(); root.title('Lator'); root.geometry('1280x720'); root.resizable(False, False)
root.configure(bg='#1a1226')
PINK = '#ec4899'; DARK = '#1a1226'; CARD = '#342844'; FG = 'white'; SUB = '#d2c8dc'
# One set of accents for borders, hover fills and panel scrims, so every
# control reads as part of the same theme.
BORDER = '#4a3a5e'; CARD_HI = '#4c3566'; CARD_LO = '#2b1a45'; PANEL = '#1e1230'

# Rounded-corner images with transparent corners. Drawn on the canvas,
# their corners show the artwork behind them (Tk widgets cannot).
_imgs = []
def _rgb(color):
    color = color.lstrip('#')
    return tuple(int(color[i:i + 2], 16) for i in (0, 2, 4))

def rounded_image(w, h, color, radius=16, alpha=255, outline=None, width=1):
    from PIL import ImageDraw
    im = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(im).rounded_rectangle([0, 0, w - 1, h - 1], radius=radius, fill=_rgb(color) + (alpha,),
                                        outline=(_rgb(outline) + (255,)) if outline else None,
                                        width=width if outline else 0)
    photo = ImageTk.PhotoImage(im)
    _imgs.append(photo)
    return photo

def ring_image(w, h, color, radius, thickness=2):
    # Transparent fill: only the outline shows, so a focus ring never hides
    # the button face under it.
    from PIL import ImageDraw
    im = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(im).rounded_rectangle([1, 1, w - 2, h - 2], radius=radius,
                                        outline=_rgb(color) + (255,), width=thickness)
    photo = ImageTk.PhotoImage(im)
    _imgs.append(photo)
    return photo

BUTTONS = []
FOCUS_BTN = [None]
VIEW = {'games': True}

def canvas_button(x, y, w, h, text, color, active, command, font, tag, kind=None, focusable=True):
    # Primary actions fill with pink; secondary controls use the card tone
    # with a thin border. Both get a soft shadow, hover and pressed tints, a
    # readable disabled face and a pink focus ring for keyboard use.
    radius = min(14, h // 2)
    primary = (color == PINK) if kind is None else (kind == 'primary')
    base = PINK if primary else CARD
    hover = (active or '#f472b6') if primary else CARD_HI
    images = dict(
        normal=rounded_image(w, h, base, radius, outline=None if primary else BORDER, width=1),
        hover=rounded_image(w, h, hover, radius, outline='#fbcfe8' if primary else '#6b5583', width=1),
        press=rounded_image(w, h, '#be185d' if primary else CARD_LO, radius,
                            outline='#fbcfe8' if primary else '#6b5583', width=1),
        disabled=rounded_image(w, h, '#6b5a7d' if primary else '#2b2038', radius,
                               outline=None if primary else BORDER, width=1))
    main.create_image(x, y + 3, anchor='nw', image=rounded_image(w, h, '#0b0613', radius, alpha=95 if primary else 60), tags=tag)
    img = main.create_image(x, y, anchor='nw', image=images['normal'], tags=tag)
    # Uppercase sits a touch low in a centred Tk line box: lift it 2 px.
    txt = main.create_text(x + w // 2, y + h // 2 - 2, text=text, fill=FG if primary else SUB, font=font, tags=tag)
    btn = dict(x=x, y=y, w=w, h=h, tag=tag, command=command, img=img, txt=txt, images=images,
               enabled=True, focusable=focusable, ring=None, primary=primary)
    def paint(name):
        if not btn['enabled']:
            name = 'disabled'
        main.itemconfigure(img, image=images[name])
        if not btn['enabled']:
            main.itemconfigure(txt, fill='#a496b2')
        elif primary or name in ('hover', 'press'):
            main.itemconfigure(txt, fill=FG)
        else:
            main.itemconfigure(txt, fill=SUB)
    def enter(e=None):
        if btn['enabled']:
            paint('hover'); main.config(cursor='hand2')
    def leave(e=None):
        paint('normal'); main.config(cursor='')
    def down(e=None):
        if btn['enabled']: paint('press')
    def up(e=None):
        if btn['enabled']:
            paint('hover'); btn['command']()
    for i in (img, txt):
        main.tag_bind(i, '<Enter>', enter)
        main.tag_bind(i, '<Leave>', leave)
        main.tag_bind(i, '<ButtonPress-1>', down)
        main.tag_bind(i, '<ButtonRelease-1>', up)
    BUTTONS.append(btn)
    return btn

def focus_button(btn):
    old = FOCUS_BTN[0]
    if old is btn:
        return
    if old is not None and old.get('ring') is not None:
        main.delete(old['ring'])
        old['ring'] = None
    FOCUS_BTN[0] = btn
    if btn is None or not btn.get('enabled', True):
        return
    r = min(14, btn['h'] // 2) + 4
    btn['ring'] = main.create_image(btn['x'] - 5, btn['y'] - 5, anchor='nw',
                                    image=ring_image(btn['w'] + 10, btn['h'] + 10, '#fbcfe8', r, 2), tags=btn['tag'])
    main.tag_raise(btn['ring'])

def enable_button(btn, on):
    btn['enabled'] = bool(on)
    main.itemconfigure(btn['img'], image=btn['images']['normal'] if on else btn['images']['disabled'])
    main.itemconfigure(btn['txt'], fill=(FG if btn['primary'] else SUB) if on else '#a496b2')
    if not on and FOCUS_BTN[0] is btn:
        focus_button(None)

def toplevel_hwnd():
    import ctypes
    u = ctypes.windll.user32
    return u.GetAncestor(root.winfo_id(), 2) or root.winfo_id()  # GA_ROOT

def window_setup():
    # Borderless window: no Windows title bar at all, so there are no
    # native minimize / maximize / close buttons duplicating the custom
    # ones drawn over the artwork. (Stripping WS_CAPTION via the child
    # HWND in the previous version left the real title bar in place.)
    try:
        root.overrideredirect(True)
    except Exception:
        pass
    try:
        import ctypes
        pref = ctypes.c_int(2)  # DWMWCP_ROUND (Windows 11 window corners)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(toplevel_hwnd(), 33, ctypes.byref(pref), ctypes.sizeof(pref))
    except Exception:
        pass
    root.geometry('1280x720')
root.after(100, window_setup)

def minimize_window():
    # A borderless window has no taskbar restore path of its own: hand
    # the window back to Windows to minimize it, then go borderless
    # again when it is restored.
    try:
        root.overrideredirect(False)
        root.iconify()
        root.bind('<Map>', lambda e: root.overrideredirect(True))
    except Exception:
        pass

def start_drag():
    try:
        import ctypes
        u = ctypes.windll.user32
        u.ReleaseCapture()
        u.SendMessageW(toplevel_hwnd(), 0xA1, 2, 0)  # WM_NCLBUTTONDOWN, HTCAPTION
    except Exception:
        pass

# Sidebar
side = tk.Frame(root, bg=DARK, width=262); side.pack(side='left', fill='y'); side.pack_propagate(False)
tk.Label(side, text='Lator', bg=DARK, fg=FG, font=('Segoe UI', 28, 'bold italic')).place(x=22, y=14)
tk.Frame(side, bg=PINK, width=86, height=4).place(x=26, y=66)
tk.Label(side, text='Games', bg=DARK, fg=FG, font=('Segoe UI', 12, 'bold')).place(x=22, y=90)
it1 = tk.Frame(side, bg=CARD, width=234, height=52); it1.place(x=14, y=124); it1.pack_propagate(False)
tk.Frame(it1, bg=PINK, width=4, height=52).pack(side='left')
# GameLogo.png, bundled inside the .exe like BG.jpg, scaled to fit a box
# without stretching (transparency kept).
def logo_image(size, radius=0):
    # Centre-cropped to a square, then scaled, with rounded corners.
    path = resource_path('GameLogo.png')
    if Image is None or not os.path.isfile(path): return None
    try:
        from PIL import ImageDraw
        im = Image.open(path).convert('RGBA')
        # The supplied logo is artwork on a black background: turn black
        # into transparency at the file's full resolution (near-black
        # fades out, bright artwork stays), before any crop or scaling.
        from PIL import ImageChops
        r, g, b, a = im.split()
        m = ImageChops.lighter(ImageChops.lighter(r, g), b)
        fade = m.point(lambda v: 0 if v <= 10 else (255 if v >= 60 else (v - 10) * 255 // 50))
        im.putalpha(ImageChops.darker(a, fade))
        sq = min(im.width, im.height)
        l, t = (im.width - sq) // 2, (im.height - sq) // 2
        im = im.crop((l, t, l + sq, t + sq)).resize((size, size), Image.LANCZOS)
        if radius:
            mask = Image.new('L', (size, size), 0)
            ImageDraw.Draw(mask).rounded_rectangle([0, 0, size - 1, size - 1], radius=radius, fill=255)
            im.putalpha(mask)
        photo = ImageTk.PhotoImage(im)
        _imgs.append(photo)
        return photo
    except Exception:
        return None
_side_logo = logo_image(36, 6)
if _side_logo is not None:
    tk.Label(it1, image=_side_logo, bg=CARD, bd=0).pack(side='left', padx=8)
else:
    tk.Label(it1, text='VI', bg=CARD, fg='#fde047', font=('Segoe UI', 11, 'bold')).pack(side='left', padx=8)
tk.Label(it1, text='Grand Theft Auto VI', bg=CARD, fg=FG, font=('Segoe UI', 10)).pack(side='left')
# A single hairline marks where the sidebar ends and the artwork starts.
tk.Frame(side, bg='#241a33', width=1, height=720).place(x=261, y=0)
# Six Multiplayer entry, Main Developers section and the bottom
# version label intentionally removed

# Main area: BG.jpg as the background image (cover-fit), with a
# dark/purple blend as a subtle scrim so text and buttons stay crisp.
# Falls back to the old purple->pink gradient if the image cannot load.
main = tk.Canvas(root, highlightthickness=0, bg='#1a1226'); main.pack(side='left', fill='both', expand=True)
def bg_redraw(event=None):
    w, h = main.winfo_width(), main.winfo_height()
    if w < 10 or h < 10: return
    if getattr(main, '_bg_size', None) == (w, h): return
    path = resource_path('BG.jpg')
    if Image is not None and os.path.isfile(path):
        try:
            from PIL import ImageFilter
            im = Image.open(path).convert('RGB')
            scale = max(w / float(im.width), h / float(im.height))
            nw, nh = max(1, int(im.width * scale + 0.5)), max(1, int(im.height * scale + 0.5))
            im = im.resize((nw, nh), Image.LANCZOS)
            x0, y0 = (nw - w) // 2, (nh - h) // 2
            im = im.crop((x0, y0, x0 + w, y0 + h))
            # Upscaled art (BG.jpg is small) gets sharpened back up.
            if scale > 1.0:
                im = im.filter(ImageFilter.UnsharpMask(radius=2, percent=90, threshold=2))
            dark = Image.new('RGB', im.size, (26, 18, 38))
            grad = Image.new('L', (256, 1))
            grad.putdata([int(215 * (1.0 - i / 255.0) ** 1.4 + 25) for i in range(256)])
            im = Image.composite(dark, im, grad.resize(im.size))
            pink = Image.new('RGB', im.size, (219, 39, 119))
            vgrad = Image.new('L', (1, 256))
            vgrad.putdata([int(70 * (i / 255.0) ** 2) for i in range(256)])
            im = Image.composite(pink, im, vgrad.resize(im.size))
            photo = ImageTk.PhotoImage(im)
            main._bg_photo = photo
            main.delete('bg')
            main.create_image(0, 0, anchor='nw', image=photo, tags='bg')
            main.tag_lower('bg')
            main._bg_size = (w, h)
            return
        except Exception:
            pass
    main.delete('grad')
    for i in range(h):
        t = i / float(h)
        r = int(76 + (219 - 76) * t); g = int(29 + (39 - 29) * t); b = int(149 + (119 - 149) * t)
        main.create_line(0, i, w, i, fill='#%02x%02x%02x' % (r, g, b), tags='grad')
    main.tag_lower('grad')
main.bind('<Configure>', bg_redraw)

# No opaque card over the artwork: the games view's widgets sit
# directly on the main canvas, over BG.jpg and its gradient scrim.
# Only their own small backgrounds show, as in the reference.
games = main
games_widgets = []
games_places = {}
SBG = '#2b1a45'
SV = 'settingsview'
settings_widgets = []
settings_places = {}

def show(g):
    VIEW['games'] = bool(g)
    if FOCUS_BTN[0] is not None and FOCUS_BTN[0]['tag'] != (GV if g else SV):
        focus_button(None)
    if g:
        main.itemconfigure(SV, state='hidden')
        for wdg in settings_widgets: wdg.place_forget()
        main.itemconfigure(GV, state='normal')
        for wdg in games_widgets: wdg.place(**games_places[wdg])
    else:
        main.itemconfigure(GV, state='hidden')
        for wdg in games_widgets: wdg.place_forget()
        main.itemconfigure(SV, state='normal')
        for wdg in settings_widgets: wdg.place(**settings_places[wdg])
    nav_mark(g)

# Top nav, Rockstar-style: plain text with a shadow, no filled box;
# the active tab gets a thin pink underline. Drawn on the canvas
# (Tk labels/buttons cannot be transparent over the artwork).
NAVFONT = ('Segoe UI', 11, 'bold')
nav_items = {}
def nav_hover(label, on):
    # A soft pink underline on hover, the full pink one on the open tab.
    ids = nav_items.get(label)
    if not ids:
        return
    active = (label == 'GAMES') == VIEW['games']
    main.itemconfigure(ids[2], fill=PINK if active else ('#f9a8d4' if on else ''))
    main.itemconfigure(ids[1], fill='white' if (active or on) else '#efe6f5')
def nav_item(x, label, width):
    ids = [main.create_text(x + 1, 41, text=label, fill='#140c20', font=NAVFONT, anchor='nw', tags='navtext'),
           main.create_text(x, 40, text=label, fill='white', font=NAVFONT, anchor='nw', tags='navtext'),
           main.create_rectangle(x, 66, x + width, 69, fill='', outline='', tags='navtext')]
    cmd = (lambda: show(True)) if label == 'GAMES' else (lambda: show(False))
    for i in ids:
        main.tag_bind(i, '<Button-1>', lambda e, c=cmd: c())
        main.tag_bind(i, '<Enter>', lambda e, l=label: (main.config(cursor='hand2'), nav_hover(l, True)))
        main.tag_bind(i, '<Leave>', lambda e, l=label: (main.config(cursor=''), nav_hover(l, False)))
    nav_items[label] = ids
    return ids
navg = nav_item(760, 'GAMES', 62)
navs = nav_item(880, 'SETTINGS', 86)
def nav_mark(g):
    main.itemconfigure(nav_items['GAMES'][2], fill=PINK if g else '')
    main.itemconfigure(nav_items['SETTINGS'][2], fill='' if g else PINK)
# SERVERS tab intentionally removed

# Window controls over the artwork (the Windows title bar is gone):
# thin minimize and close glyphs with a shadow, no maximize. The top
# strip of the artwork drags the window.
CW = 1280 - 262
WIN_CTRLS = []
def win_control(x, glyph, hover, command):
    r = main.create_rectangle(x, 0, x + 46, 32, fill='', outline='', tags='wincontrol')
    s = main.create_text(x + 24, 17, text=glyph, fill='#140c20', font=('Segoe UI', 10), tags='wincontrol')
    t = main.create_text(x + 23, 16, text=glyph, fill='white', font=('Segoe UI', 10), tags='wincontrol')
    for i in (r, s, t):
        main.tag_bind(i, '<Button-1>', lambda e, c=command: c())
    WIN_CTRLS.append((x, r, hover, command))
win_control(CW - 92, '\u2014', '#3b2a52', minimize_window)
win_control(CW - 46, '\u2715', '#e81123', lambda: root.destroy())
def ctrl_at(e):
    if e.y < 32:
        for c in WIN_CTRLS:
            if c[0] <= e.x < c[0] + 46: return c
    return None
def on_motion(e):
    hit = ctrl_at(e)
    for c in WIN_CTRLS: main.itemconfigure(c[1], fill=c[2] if c is hit else '')
def on_press(e):
    # Drag only: the window controls fire from their own items, so a
    # press anywhere else on the canvas can never close or minimize
    # the launcher (tab clicks included).
    if ctrl_at(e) is None and e.y < 32: start_drag()
main.bind('<Motion>', on_motion, add='+')
main.bind('<Leave>', lambda e: [main.itemconfigure(c[1], fill='') for c in WIN_CTRLS], add='+')
main.bind('<ButtonPress-1>', on_press, add='+')
side.bind('<ButtonPress-1>', lambda e: start_drag() if e.y < 84 else None)

# ---- GAMES view ----
BG = '#331e56'
# Tk labels cannot have a transparent background, so the games view's
# text is drawn straight onto the canvas over BG.jpg, with a soft
# shadow for readability.
GV = 'gamesview'
class CText:
    def __init__(self, x, y, text, fill, font, width=0):
        self.ids = [main.create_text(x + 1, y + 1, text=text, fill='#140c20', font=font, anchor='nw', width=width, tags=GV),
                    main.create_text(x, y, text=text, fill=fill, font=font, anchor='nw', width=width, tags=GV)]
    def config(self, text=None, fg=None):
        if text is not None:
            for i in self.ids: main.itemconfigure(i, text=text)
        if fg is not None: main.itemconfigure(self.ids[1], fill=fg)
_main_logo = logo_image(110, 14)
if _main_logo is not None:
    main.create_image(48, 164, anchor='sw', image=_main_logo, tags=GV)
else:
    CText(48, 78, 'VI', 'white', ('Segoe UI', 48, 'bold italic'))
CText(48, 172, 'Grand Theft Auto VI', FG, ('Segoe UI', 26, 'bold'))
CText(48, 222, 'Lator  &  Victory Runtime', '#f0dceb', ('Segoe UI', 12, 'italic'))
main.create_rectangle(48, 274, 114, 277, fill=PINK, outline='', tags=GV)
CText(48, 286, 'Game Folder', FG, ('Segoe UI', 11, 'bold'))
folder_var = tk.StringVar(value=S['game_folder'])
folder_status = CText(48, 358, '', '#bbf7d0', ('Segoe UI', 9))
def refresh_status(*a):
    f = folder_var.get().strip()
    if os.path.isfile(os.path.join(f, GAME_EXE)): folder_status.config(text='Found: ' + GAME_EXE, fg='#bbf7d0')
    elif os.path.isdir(f): folder_status.config(text='Folder exists, but ' + GAME_EXE + ' was not found inside it.', fg='#fed7aa')
    else: folder_status.config(text='Folder not found - use Browse... to select your game folder.', fg='#fecaca')
folder_var.trace('w', refresh_status)
main.create_image(48, 318, anchor='nw', image=rounded_image(520, 34, CARD, 12, outline=BORDER, width=1), tags=GV)
tk.Entry(games, textvariable=folder_var, bg='#2b1f3b', fg=FG, insertbackground='white', relief='flat', font=('Segoe UI', 10), bd=0, highlightthickness=0).place(x=60, y=323, width=496, height=24)
def browse():
    d = filedialog.askdirectory(title='Select the game folder (containing ' + GAME_EXE + ')', initialdir=folder_var.get())
    if d: folder_var.set(d); S['game_folder'] = d; save(S)
canvas_button(580, 318, 110, 34, 'Browse...', CARD, '#4c3566', browse, ('Segoe UI', 10), GV)
# Status strip: a soft panel keeps run messages readable over the art.
main.create_image(40, 540, anchor='nw', image=rounded_image(700, 148, PANEL, 16, alpha=185, outline=BORDER, width=1), tags=GV)
main.create_text(56, 552, text='STATUS', fill='#f0c8e2', font=('Segoe UI', 8, 'bold'), anchor='nw', tags=GV)
status = CText(56, 570, 'Ready. Pick your game folder, then press RUN NOW.', SUB, ('Segoe UI', 9), width=672)

def forbidden(folder):
    full = os.path.normpath(folder).lower().rstrip('\\')
    parts = full.split('\\')
    if BACKUP_NAME in parts: return True
    return 'proxy' in parts

def collect():
    S['max_fps'] = max(15, min(240, int(fps_var.get()))); S['display'] = disp_var.get(); S['resolution'] = res_var.get() if res_var.get() in RESOLUTIONS else DEF['resolution']; S['render_scale'] = clamp_render_scale(render_var.get())
    S['preset'] = preset_var.get(); S['ambient'] = max(0, min(150, amb_var.get())) / 100.0; S['tex_budget'] = max(512, min(4096, int(tex_var.get())))
    S['brightness'] = max(50, min(200, bright_var.get())) / 100.0; S['contrast'] = max(50, min(150, contr_var.get())) / 100.0
    S['saturation'] = max(0, min(200, sat_var.get())) / 100.0; S['sharpness'] = max(0, min(90, sharp_var.get())) / 100.0
    S['lift'] = max(-5, min(10, lift_var.get())) / 100.0
    S['color_r'] = max(80, min(120, balr_var.get())) / 100.0; S['color_g'] = max(80, min(120, balg_var.get())) / 100.0; S['color_b'] = max(80, min(120, balb_var.get())) / 100.0
    S['tex_room'] = max(50, min(95, int(room_var.get()))); S['card_windows'] = max(128, min(2048, int(cardw_var.get()))); S['pipe_wait'] = max(0, min(50, int(pipe_var.get())))
    S['mouse_sens'] = sens_var.get() / 100.0; S['invert_y'] = bool(inv_var.get()); S['capture'] = bool(cap_var.get())
    S['game_folder'] = folder_var.get().strip(); save(S)

def read_tail(path, lines=40):
    try:
        with open(path, 'rb') as f:
            f.seek(0, os.SEEK_END)
            size = f.tell()
            f.seek(max(0, size - 65536))
            text = f.read().decode('utf-8', 'replace')
        return '\n'.join(text.splitlines()[-lines:])
    except Exception:
        return ''


# The runtime's first words that name a known reason for an early stop, and
# what a reporter should do about each. Matched against the log's tail only.
STOP_CAUSES = (
    ('does not support avx2', 'The CPU has no AVX2. This game needs it: run on a CPU from 2013 or later.'),
    ('the title\'s own dlls are missing', 'The game folder is incomplete: copy every file of the package beside game_scarlett_master.exe.'),
    ('no host d3d12 device', 'No D3D12 device: the graphics card or its driver refused one. Update the graphics driver, and on a laptop make sure the game runs on the fast card.'),
    ('no d3d12 device', 'No D3D12 device: the graphics card or its driver refused one. Update the graphics driver, and on a laptop make sure the game runs on the fast card.'),
    ('host gpu failure', 'The host GPU lost its device (driver reset or crash). Update the driver and lower Render Scale / Texture Budget.'),
    ('device removed', 'The host GPU lost its device (driver reset or crash). Update the driver and lower Render Scale / Texture Budget.'),
    ('windows can give the game', 'Windows ran out of commit memory: make the page file 32 GB or larger (system managed) and close other programs.'),
    ('not found in the selected folder', 'The game folder does not hold game_scarlett_master.exe.'),
)


def early_stop_reason(err_text):
    low = err_text.lower()
    for needle, why in STOP_CAUSES:
        if needle in low:
            return why
    return 'The runtime ended before the game showed a window. The last lines of its log are in the file below.'


def write_launch_report(staged, game_exe, env):
    # One file with what a report needs: the PC, the driver, the settings and
    # the switches this run was given. Written before the runtime starts.
    try:
        path = os.path.join(TRIAL, 'logs', 'lator_launch.txt')
        cache = warm_cache('cache')
        with open(path, 'w') as f:
            f.write('Lator launch report %s\n' % time.strftime('%Y-%m-%d %H:%M:%S'))
            f.write('Lator       %s\n' % os.path.abspath(sys.argv[0]))
            f.write('Runtime     %s (%d bytes)\n' % (staged, os.path.getsize(staged) if os.path.isfile(staged) else 0))
            f.write('Game exe    %s\n' % game_exe)
            f.write('Windows     %s\n' % platform.platform())
            f.write('CPU         %s (%d threads)\n' % (PC['cpu'] or 'not read', PC['cores']))
            f.write('RAM         %d GB, screen %dx%d\n' % (PC['ram_gb'], PC['screen'][0], PC['screen'][1]))
            f.write('GPU         %s (%d GB), tier %s\n' % (PC['gpu'] or 'not named by nvidia-smi: AMD/Intel cards are named in lator_console.err', PC['vram_gb'], PC['tier']))
            for label, sub in (('Shaders', 'shaders'), ('Pipelines', 'pipelines')):
                p = os.path.join(cache, sub)
                f.write('%s   %s (%s)\n' % (label.ljust(11), p, 'present' if os.path.isdir(p) else 'missing: the loading screen will compile'))
            f.write('Settings    %s\n' % json.dumps(S, sort_keys=True))
            f.write('Switches\n')
            for k in sorted(env):
                if k.startswith('VICTORY_'):
                    f.write('  %s=%s\n' % (k, env[k]))
        return path
    except Exception:
        return ''


def watch_first_minutes(proc, logs):
    # A report that says "it does not start" has no reason with it: wait a
    # minute for the runtime to end by itself, then say why and write the
    # lines it left. lator_last_exit.txt is what a reporter sends.
    for _ in range(120):
        if proc.poll() is not None:
            break
        time.sleep(0.5)
    code = proc.poll()
    if code is None:
        def alive():
            status.config(text='Running (pid %d). No window yet: the world load takes a minute on some PCs.\nLogs: %s' % (proc.pid, logs), fg='#bbf7d0')
        root.after(0, alive)
        return
    err = read_tail(os.path.join(logs, 'lator_console.err'), 40)
    out = read_tail(os.path.join(logs, 'lator_console.log'), 6)
    why = early_stop_reason(err)
    path = os.path.join(logs, 'lator_last_exit.txt')
    try:
        with open(path, 'w') as f:
            f.write('Lator: the runtime ended by itself\n')
            f.write('exit code   %s\n' % code)
            f.write('reason      %s\n\n' % why)
            f.write('--- stdout (last lines) ---\n%s\n\n' % out)
            f.write('--- stderr (last lines) ---\n%s\n' % err)
    except Exception:
        pass
    def ended():
        status.config(text='The runtime ended by itself (exit code %s).\n%s\nSend this file: %s' % (code, why, path), fg='#fed7aa')
    root.after(0, ended)


def start_game(staged, staging, env, game_exe):
    logs = os.path.join(TRIAL, 'logs')
    try:
        os.makedirs(logs, exist_ok=True)
    except Exception:
        pass
    # The run before this one is kept, so a reporter who presses RUN again does
    # not lose the log of the run that failed.
    for name in ('lator_console.log', 'lator_console.err'):
        src = os.path.join(logs, name)
        try:
            if os.path.isfile(src):
                os.replace(src, src + '.prev')
        except Exception:
            pass
    try:
        out = open(os.path.join(logs, 'lator_console.log'), 'wb')
        err = open(os.path.join(logs, 'lator_console.err'), 'wb')
        proc = subprocess.Popen([staged, 'run', game_exe, '--execute', '--console', 'series-s'], cwd=staging, env=env, stdout=out, stderr=err)
    except Exception as ex:
        # A launcher that fails here used to look like a button that does
        # nothing (no console window shows the traceback).
        try:
            out.close(); err.close()
        except Exception:
            pass
        messagebox.showerror('Lator', 'The runtime could not start:\n%s\n\nSee %s' % (ex, logs))
        status.config(text='The runtime could not start: %s' % ex, fg='#fecaca')
        return
    report = write_launch_report(staged, game_exe, env)
    status.config(text='Launched (pid %d) - staged in %s\nMax FPS %d - Resolution %s - press F11 in-game for fullscreen.\nLogs: %s%s\nIf no window shows, send lator_last_exit.txt and lator_console.err from that folder.' % (
        proc.pid, staging, S['max_fps'], resolution_env(S['resolution']), logs, ('\nReport: ' + report) if report else ''), fg='#bbf7d0')
    threading.Thread(target=watch_first_minutes, args=(proc, logs), daemon=True).start()
    # The two start buttons dim for a moment, so a second click cannot start
    # a second runtime over the first.
    for b in LAUNCH_BTNS: enable_button(b, False)
    root.after(2500, lambda: [enable_button(b, True) for b in LAUNCH_BTNS])

def run_prewarm_then_launch(staged, staging, env, game_exe):
    # Pre-install screen: BG.jpg (bundled via _MEIPASS / resource_path) as the
    # backdrop, live status text on the left directly above the progress bar,
    # and the bar itself. Steps run on a worker thread; the UI is only ever
    # touched from the Tk thread through the queue poll below.
    folder = os.path.dirname(game_exe)
    win = tk.Toplevel(root); win.title('Lator - Pre-compile'); win.geometry('960x540'); win.resizable(False, False); win.configure(bg=DARK)
    cv = tk.Canvas(win, width=960, height=540, highlightthickness=0, bg=DARK); cv.pack(fill='both', expand=True)
    try:
        path = resource_path('BG.jpg')
        if Image is not None and os.path.isfile(path):
            im = Image.open(path).convert('RGB')
            scale = max(960 / float(im.width), 540 / float(im.height))
            nw, nh = max(1, int(im.width * scale + 0.5)), max(1, int(im.height * scale + 0.5))
            im = im.resize((nw, nh), Image.LANCZOS)
            x0, y0 = (nw - 960) // 2, (nh - 540) // 2
            im = im.crop((x0, y0, x0 + 960, y0 + 540))
            dark = Image.new('RGB', im.size, (26, 18, 38))
            im = Image.blend(im, dark, 0.35)
            photo = ImageTk.PhotoImage(im); win._bg_photo = photo
            cv.create_image(0, 0, anchor='nw', image=photo)
    except Exception:
        pass
    cv.create_text(49, 49, text='Install / Pre-compile Shaders & Pipelines', fill='#140c20', font=('Segoe UI', 22, 'bold'), anchor='nw')
    cv.create_text(48, 48, text='Install / Pre-compile Shaders & Pipelines', fill='white', font=('Segoe UI', 22, 'bold'), anchor='nw')
    cv.create_text(48, 92, text='Every shader earlier runs captured and every pipeline they created is prepared now, so the world does not stutter or pop in on first use.', fill='white', font=('Segoe UI', 11), anchor='nw')
    # A soft panel behind the live lines, so the output never fights the art.
    cv.create_image(36, 128, anchor='nw', image=rounded_image(888, 376, PANEL, 20, alpha=190, outline=BORDER, width=1))
    cv.create_text(64, 152, text='STATUS', fill='#f0c8e2', font=('Segoe UI', 8, 'bold'), anchor='nw')
    status_id = cv.create_text(64, 172, text='Preparing...', fill='white', font=('Segoe UI', 11, 'bold'), anchor='nw', width=832)
    pct_id = cv.create_text(896, 148, text='0%', fill='#f9a8d4', font=('Segoe UI', 16, 'bold'), anchor='ne')
    step_id = cv.create_text(64, 448, text='Step 1 of 2', fill=SUB, font=('Segoe UI', 9), anchor='nw')
    cv.create_rectangle(64, 470, 896, 494, fill='#251536', outline=BORDER, width=1)
    fill_id = cv.create_rectangle(64, 470, 64, 494, fill=PINK, outline='')
    gloss_id = cv.create_line(64, 471, 64, 471, fill='#f9a8d4', width=1)
    q = queue.Queue(); state = {'frac': 0.0}
    def apply(frac, text=None, step=None):
        state['frac'] = max(state['frac'], min(1.0, frac))
        right = 64 + 832 * state['frac']
        cv.coords(fill_id, 64, 470, right, 494)
        cv.coords(gloss_id, 64, 471, max(64, right), 471)
        cv.itemconfigure(pct_id, text='%d%%' % round(state['frac'] * 100))
        if step: cv.itemconfigure(step_id, text='Step %d of 2' % step)
        if text: cv.itemconfigure(status_id, text=text[:110])
    def worker():
        # Step 1 translates the shaders the runs captured (a container the
        # title keeps packed is not a file the walk can read) and those
        # loose in the game folder. Step 2 makes the host pipeline of every
        # pipeline earlier runs created (tens of thousands), not only of the
        # few thousand a run drew with: those few were why the world still
        # made pipelines at first sight, which pops assets in.
        steps = [(0.0, 0.30, 'Translating shaders', [staged, 'shaders', folder]),
                 (0.30, 1.0, 'Compiling pipelines', [staged, 'warm'])]
        try:
            for n, (lo, hi, label, args) in enumerate(steps, 1):
                q.put(('status', lo, label + '...', n))
                proc = subprocess.Popen(args, cwd=staging, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors='replace')
                for line in proc.stdout:
                    # Nothing raw reaches the canvas: control sequences are
                    # taken out before the line is shown.
                    line = ANSI.sub('', line).strip()
                    if not line: continue
                    frac = lo
                    # A completed pre-compile that found nothing changed says
                    # so, and the step is over at once.
                    if 'up to date' in line.lower() or 'nothing has changed' in line.lower():
                        frac = hi
                    # The shaders earlier runs captured: "book 4000 of 19106".
                    m = re.search(r'book\s+(\d+) of (\d+)', line)
                    if m and int(m.group(2)): frac = lo + (hi - lo) * int(m.group(1)) / int(m.group(2))
                    m = re.search(r'(\d+) shaders in the cache', line)
                    if m: frac = lo + min(hi - lo, int(m.group(1)) / 15000.0 * (hi - lo))
                    # The pipelines made: "1000 of 88568, 120 s".
                    m = re.search(r'^(\d+) of (\d+)', line)
                    if m and int(m.group(2)): frac = lo + (hi - lo) * int(m.group(1)) / int(m.group(2))
                    if ' made in ' in line: frac = hi
                    q.put(('status', frac, label + ': ' + line, n))
                proc.wait()
                q.put(('status', hi, label + ' done.', n))
        except Exception as ex:
            q.put(('status', state['frac'], 'Pre-compile note: ' + str(ex), 1))
        q.put(('done', 1.0, 'Ready - launching...', 2))
    threading.Thread(target=worker, daemon=True).start()
    def poll():
        done = False
        try:
            while True:
                kind, frac, text, step = q.get_nowait()
                if kind == 'done':
                    apply(1.0, text, step); done = True; break
                apply(frac, text, step)
        except queue.Empty:
            pass
        if done: win.after(600, lambda: (win.destroy(), start_game(staged, staging, env, game_exe)))
        else: win.after(100, poll)
    poll()

def launch(precompile=False):
    collect()
    folder = S['game_folder']
    if forbidden(folder):
        messagebox.showwarning('Lator', 'That folder is protected (proxy / clean backup) and will not be touched. Pick the game folder instead.'); return
    game_exe = os.path.join(folder, GAME_EXE)
    if not os.path.isfile(game_exe):
        messagebox.showerror('Lator', GAME_EXE + ' not found in the selected folder.'); return
    victory_src = find_victory()
    if not os.path.isfile(victory_src):
        messagebox.showerror('Lator', 'victory.exe is missing from this Lator download.\nPlease re-download the complete Lator.exe - the runtime is bundled inside it, nothing needs to be built.'); return
    for p in subprocess.run(['taskkill', '/F', '/IM', 'victory.exe'], capture_output=True).args: pass
    staging = os.path.join(folder, 'LatorRuntime')
    if not os.path.isdir(staging): os.makedirs(staging)
    staged = os.path.join(staging, 'victory.exe')
    try:
        shutil.copy2(victory_src, staged)
    except Exception as ex:
        status.config(text='Staging copy failed (' + str(ex) + ') - launching the bundled runtime instead.'); staged = victory_src
    toml = "[paths]\ngame_dir = '%s'\ncache_dir = '%s'\ndata_dir = '%s'\ntest_titles = []\n" % (
        folder, warm_cache('cache'), warm_cache('data'))
    with open(os.path.join(staging, 'victory.toml'), 'w') as f: f.write(toml)
    with open(os.path.join(staging, 'lator-settings.json'), 'w') as f: json.dump(S, f, indent=2)
    for d in ('logs', 'cache', 'data'):
        p = os.path.join(TRIAL, d)
        if not os.path.isdir(p): os.makedirs(p)
    inp = os.path.join(TRIAL, 'input.txt')
    try:
        with open(inp, 'w') as f: f.write('')
    except Exception: pass
    env = dict(os.environ)
    cache_dir = warm_cache('cache'); data_dir = warm_cache('data')
    base = dict(VICTORY_GAME_DIR=folder, VICTORY_CACHE_DIR=cache_dir, VICTORY_DATA_DIR=data_dir,
        VICTORY_ONE_PAD='1', VICTORY_GLYPH_KEYS='1', VICTORY_PROMPTS='keys', VICTORY_MOUSE_CAPTURE='1' if S['capture'] else '0', VICTORY_MOUSE_SENS='%.2f' % S['mouse_sens'],
        VICTORY_MOUSE_INVERT_Y='1' if S['invert_y'] else '0', VICTORY_INPUT_FILE=inp, VICTORY_TEXTURE_NO_WAIT='1', VICTORY_RELAY='2',
        VICTORY_WIDE_BACK='1', VICTORY_CARD_REHASH_RUNS='1', VICTORY_JOIN_COPIES='1', VICTORY_INDIRECT_WINDOW='1', VICTORY_RELAY_COPY='1',
        VICTORY_CARD_STEPS='2', VICTORY_INDIRECT_BATCH='2', VICTORY_MAP_THREADS='auto', VICTORY_TITLE_PRIORITIES='0', VICTORY_CARD_AWAKE='1',
        VICTORY_SHOW_AFTER='1', VICTORY_AMBIENT='%.2f' % S['ambient'], VICTORY_D3D12_DRED='light', VICTORY_SKIP_PIPELINES='none',
        VICTORY_JOIN_PARTS='8', VICTORY_UPLOAD_AHEAD='1', VICTORY_PIPELINE_WAIT_MS=str(S['pipe_wait']),
        # A pass over the screen (the sky, the lighting tables, hair) is run
        # once and never again. With 8 ms of budget it was dropped and the
        # world stayed dark. It gets its own budget below the title's end.
        VICTORY_SCREEN_WAIT_MS='15000',
        VICTORY_PIPELINE_BOOK='1', VICTORY_NO_WATCHDOG='1', VICTORY_DYNAMIC_SLOTS='524288', VICTORY_OWN_UPSCALER='1', VICTORY_BVH_MISS='1',
        VICTORY_CARD_BUFFERS_MIN_MB='1', VICTORY_CARD_BUFFERS_MB='1024', VICTORY_CARD_WINDOWS_MB=str(S['card_windows']),
        VICTORY_COMPOSE='1', VICTORY_F16_NEAREST='1', VICTORY_PANEL='1', VICTORY_THIN='0',
        # A scene arrives as a backlog of tens of thousands of textures. Sized
        # by the card (96 MB on 6 GB and less, 192 MB above that), with the
        # backlog's three-times budget on, so a new place fills in seconds
        # instead of staying black for minutes. It was 32 MB with the catch-up
        # off, which is why structures stayed dark and then popped in.
        VICTORY_TEXTURE_STAGE_MB='96' if S['tex_budget'] <= 2048 else '192',
        # Presents wait for the screen's next refresh instead of going out
        # the moment they are made: frame times stop drifting between whole
        # refreshes, which took the small judder out of a 30 FPS cap.
        VICTORY_TEARING='0',
        VICTORY_TEXTURE_STAGE_MS='250', VICTORY_TEXTURE_CATCHUP='1', VICTORY_TEXTURE_KEEP='1', VICTORY_TEXTURE_AWAY_MS='15000',
        # A texture whose pages the title unmaps is not dropped at once: the
        # old host copy stays until it comes back, so faces and glass no
        # longer go black and pop in again. And the first fill waits for
        # title memory to hold still, so a random block of colour cannot be
        # uploaded as a face.
        VICTORY_TEXTURE_FIRST_WAIT='1', VICTORY_TEXTURE_CHANGE_WAIT='1',
        VICTORY_WINDOWS_BAR_MB='0', VICTORY_WINDOW_KB='1024', VICTORY_WINDOW_TAILS='1', VICTORY_RIPE_BLOCKS='4',
        VICTORY_LOW_MEMORY_MB='5120', VICTORY_KEEP_FREED='0', VICTORY_TEXTURE_BUDGET_MB=str(S['tex_budget']),
        VICTORY_TEXTURE_ROOM_PERCENT=str(S['tex_room']), VICTORY_KEEP_SNAPSHOTS_MB='64', VICTORY_MEMORY_CARD_MB='1024',
        VICTORY_RENDER_SCALE=S['render_scale'], VICTORY_FRAME_CAP=str(S['max_fps']), VICTORY_DISPLAY_MODE=resolution_env(S['resolution']),
        VICTORY_BRIGHTNESS='%.2f' % S.get('brightness', 1.35), VICTORY_CONTRAST='%.2f' % S.get('contrast', 1.15),
        VICTORY_SATURATION='%.2f' % S.get('saturation', 1.40), VICTORY_SHARPNESS='%.2f' % S.get('sharpness', 0.70),
        VICTORY_LIFT='%.2f' % S.get('lift', 0.03),
        VICTORY_COLOR_BALANCE='%.2f,%.2f,%.2f' % (S.get('color_r', 1.00), S.get('color_g', 1.00), S.get('color_b', 1.00)))
    env.update(base)
    replacements = replace_shaders_folder()
    if replacements: env['VICTORY_SHADER_REPLACE'] = replacements
    else: env.pop('VICTORY_SHADER_REPLACE', None)
    env.pop('VICTORY_FETCH_PARTS', None)  # forced off; no allow_new_window / geometry gates anywhere
    env.pop('VICTORY_LIVE_FILE', None)  # a stale live file would override the render scale chosen here
    if precompile:
        run_prewarm_then_launch(staged, staging, env, game_exe); return
    start_game(staged, staging, env, game_exe)

run_btn = canvas_button(48, 404, 280, 52, 'RUN NOW', PINK, '#f472b6', launch, ('Segoe UI', 13, 'bold'), GV, kind='primary')
pre_btn = canvas_button(404, 404, 330, 52, 'PRE-COMPILE SHADERS', CARD, CARD_HI, lambda: launch(True), ('Segoe UI', 11, 'bold'), GV)
canvas_button(340, 404, 52, 52, '...', CARD, CARD_HI, lambda: show(False), ('Segoe UI', 13, 'bold'), GV)
LAUNCH_BTNS = [run_btn, pre_btn]
CText(48, 476, 'RUN NOW stages victory.exe + config into <Game Folder>\\LatorRuntime and starts it with your Settings. PRE-COMPILE SHADERS translates every shader earlier runs captured and compiles every pipeline they created first, with a progress screen, then starts it the same way. The first full pass can take a while; it resumes where it stopped.\nThe proxy folder and victory-trial-clean-backup-20261205 are never read, copied or written.', '#f0e1f0', ('Segoe UI', 9), width=660)
refresh_status()
games_widgets = list(main.winfo_children())
games_places = {wdg: {k: v for k, v in wdg.place_info().items() if k in ('x', 'y', 'width', 'height', 'relx', 'rely', 'relwidth', 'relheight', 'anchor')} for wdg in games_widgets}

# ---- KEYBOARD ----
# Tab moves a pink ring round the buttons of the view on screen and Enter
# presses the ringed one. Clicking the artwork hands focus back from the
# settings fields; the fields keep their own Tab order.
def tab_focus(step=1):
    items = [b for b in BUTTONS if b['tag'] == (GV if VIEW['games'] else SV) and b['focusable'] and b['enabled']]
    if not items:
        return
    cur = FOCUS_BTN[0]
    if cur not in items:
        focus_button(items[0] if step > 0 else items[-1])
    else:
        focus_button(items[(items.index(cur) + step) % len(items)])
def press_focused():
    btn = FOCUS_BTN[0]
    if btn is not None and btn['enabled']:
        btn['command']()
main.configure(takefocus=1)
main.bind('<ButtonPress-1>', lambda e: main.focus_set(), add='+')
main.bind('<Tab>', lambda e: (tab_focus(1), 'break')[1])
try:
    main.bind('<Shift-Tab>', lambda e: (tab_focus(-1), 'break')[1])
except tk.TclError:
    pass
main.bind('<Return>', lambda e: (press_focused(), 'break')[1])
main.bind('<Escape>', lambda e: focus_button(None))

# ---- SETTINGS view ----
# Settings sits on a translucent rounded panel over the same artwork.
SX, SY = 48, 84
# A soft shadow and a thin border lift the panel off the artwork without
# hiding it.
main.create_image(SX - 18, SY - 8, anchor='nw', image=rounded_image(904, 648, '#0b0613', 26, alpha=90), tags=SV)
main.create_image(SX - 16, SY - 6, anchor='nw', image=rounded_image(900, 640, PANEL, 22, alpha=205, outline=BORDER, width=1), tags=SV)
main.create_text(SX + 1, SY + 3, text='Settings', fill='#140c20', font=('Segoe UI', 22, 'bold'), anchor='nw', tags=SV)
main.create_text(SX, SY + 2, text='Settings', fill=FG, font=('Segoe UI', 22, 'bold'), anchor='nw', tags=SV)
def style(wdg):
    for k, v in dict(bg=CARD, fg=FG, relief='flat', bd=0, highlightthickness=0, activebackground='#4c3566', activeforeground=FG,
                     insertbackground=FG, buttonbackground=CARD, troughcolor='#4c3566').items():
        try: wdg.configure(**{k: v})
        except tk.TclError: pass
    try: wdg['menu'].configure(bg=CARD, fg=FG, activebackground=PINK, activeforeground=FG, bd=0)
    except Exception: pass
fps_var = tk.IntVar(value=int(S['max_fps'])); disp_var = tk.StringVar(value=S['display']); res_var = tk.StringVar(value=S['resolution']); render_var = tk.StringVar(value=S['render_scale'])
preset_var = tk.StringVar(value=S['preset']); amb_var = tk.IntVar(value=int(S['ambient'] * 100)); tex_var = tk.IntVar(value=int(S['tex_budget']))
bright_var = tk.IntVar(value=int(S.get('brightness', 1.35) * 100)); contr_var = tk.IntVar(value=int(S.get('contrast', 1.15) * 100)); sat_var = tk.IntVar(value=int(S.get('saturation', 1.40) * 100)); sharp_var = tk.IntVar(value=int(S.get('sharpness', 0.70) * 100))
lift_var = tk.IntVar(value=int(S.get('lift', 0.03) * 100)); balr_var = tk.IntVar(value=int(S.get('color_r', 1.00) * 100)); balg_var = tk.IntVar(value=int(S.get('color_g', 1.00) * 100)); balb_var = tk.IntVar(value=int(S.get('color_b', 1.00) * 100))
room_var = tk.IntVar(value=int(S['tex_room'])); cardw_var = tk.IntVar(value=int(S['card_windows'])); pipe_var = tk.IntVar(value=int(S['pipe_wait']))
sens_var = tk.IntVar(value=int(S['mouse_sens'] * 100)); inv_var = tk.IntVar(value=1 if S['invert_y'] else 0); cap_var = tk.IntVar(value=1 if S['capture'] else 0)
# Custom Settings controls in the launcher's style: the native Spinbox
# arrows and Scale slider render black on this theme, so the spin fields
# get their own purple arrow buttons and the dropdowns are Menubuttons.
def spin(var, lo, hi, step=1):
    fr = tk.Frame(main, bg=CARD, bd=0, highlightthickness=0)
    tk.Entry(fr, textvariable=var, bg=CARD, fg=FG, insertbackground=FG, relief='flat', bd=0, font=('Segoe UI', 10)).place(x=8, y=5, width=196, height=18)
    def bump(d):
        try: var.set(max(lo, min(hi, int(var.get()) + d * step)))
        except Exception: pass
    tk.Button(fr, text='\u25b2', bg='#4c3566', fg=FG, activebackground=PINK, activeforeground=FG, relief='flat', bd=0, highlightthickness=0, font=('Segoe UI', 7), command=lambda: bump(1)).place(x=232, y=0, width=24, height=14)
    tk.Button(fr, text='\u25bc', bg='#4c3566', fg=FG, activebackground=PINK, activeforeground=FG, relief='flat', bd=0, highlightthickness=0, font=('Segoe UI', 7), command=lambda: bump(-1)).place(x=232, y=14, width=24, height=14)
    return fr
def dropdown(var, *values):
    mb = tk.Menubutton(main, textvariable=var, bg=CARD, fg=FG, activebackground='#4c3566', activeforeground=FG, relief='flat', bd=0, highlightthickness=0, font=('Segoe UI', 10), anchor='w', padx=10, indicatoron=False)
    menu = tk.Menu(mb, tearoff=0, bg=CARD, fg=FG, activebackground=PINK, activeforeground=FG, bd=0)
    for v in values: menu.add_radiobutton(label=v, variable=var, value=v)
    mb.configure(menu=menu)
    return mb
def group_head(x, width, y, label):
    # Section heading with a hairline rule: the same shape for both columns,
    # so the panel reads as two tidy groups.
    main.create_text(x + 1, SY + y + 1, text=label, fill='#140c20', font=('Segoe UI', 9, 'bold'), anchor='nw', tags=SV)
    main.create_text(x, SY + y, text=label, fill='#f0c8e2', font=('Segoe UI', 9, 'bold'), anchor='nw', tags=SV)
    main.create_line(x, SY + y + 16, x + width, SY + y + 16, fill='#5a4472', tags=SV)
def row(y, label, widget):
    main.create_text(SX + 1, SY + y + 6, text=label, fill='#140c20', font=('Segoe UI', 10), anchor='nw', tags=SV)
    main.create_text(SX, SY + y + 5, text=label, fill=SUB, font=('Segoe UI', 10), anchor='nw', tags=SV)
    style(widget)
    widget.place(x=SX + 250, y=SY + y, width=260, height=28)
def apply_preset(*a):
    if preset_var.get() == 'Low Memory': tex_var.set(1024); render_var.set('0.30'); cardw_var.set(256)
    elif preset_var.get() == 'Performance': tex_var.set(3072); render_var.set('0.50'); cardw_var.set(512)
    else: tex_var.set(2048); render_var.set('0.30'); cardw_var.set(512)
preset_var.trace('w', apply_preset)
PC = detect_pc()
def pc_summary():
    bits = ['%d GB RAM' % PC['ram_gb'], '%d threads' % PC['cores'], '%dx%d' % PC['screen']]
    if PC['gpu']: bits.append(PC['gpu'] + (' %d GB' % PC['vram_gb'] if PC['vram_gb'] else ''))
    if PC['cpu']: bits.append(PC['cpu'])
    return 'Detected PC: ' + ', '.join(bits)
group_head(SX + 542, 300, 48, 'Smart Auto-Tuning')
main.create_text(SX + 542, SY + 70, text=pc_summary(), fill=SUB, font=('Segoe UI', 9), anchor='nw', width=296, tags=SV)
tune_note = main.create_text(SX + 542, SY + 292, text='Pick a profile to preview it in the fields. Save Settings keeps it; LAUNCH applies it.', fill='#f0e1f0', font=('Segoe UI', 9), anchor='nw', width=296, tags=SV)
def apply_tune(kind, label):
    p = tuned_profile(kind, PC)
    preset_var.set(p['preset']); res_var.set(p['resolution']); fps_var.set(p['max_fps']); render_var.set(p['render_scale']); amb_var.set(p['ambient']); tex_var.set(p['tex_budget']); room_var.set(p['tex_room']); cardw_var.set(p['card_windows']); pipe_var.set(p['pipe_wait'])
    main.itemconfigure(tune_note, text=label + ' is in the fields now. Click Save Settings to keep it, then LAUNCH.')
canvas_button(SX + 542, SY + 150, 300, 38, 'Recommended for PC', PINK, '#f472b6', lambda: apply_tune('recommended', 'Recommended for PC'), ('Segoe UI', 10, 'bold'), SV, kind='primary')
canvas_button(SX + 542, SY + 198, 300, 38, 'Best Quality for PC', CARD, CARD_HI, lambda: apply_tune('quality', 'Best Quality for PC'), ('Segoe UI', 10), SV)
canvas_button(SX + 542, SY + 246, 300, 38, 'Highest FPS for PC', CARD, CARD_HI, lambda: apply_tune('fps', 'Highest FPS for PC'), ('Segoe UI', 10), SV)
group_head(SX + 542, 300, 336, 'Colour Correction')
def grade_row(dy, label, var, lo, hi):
    main.create_text(SX + 542, SY + dy, text=label, fill=SUB, font=('Segoe UI', 9), anchor='nw', tags=SV)
    # The live value sits at the right edge of the column, level with its label.
    val = main.create_text(SX + 842, SY + dy, text=str(var.get()), fill='#f0c8e2', font=('Segoe UI', 9), anchor='ne', tags=SV)
    def show_value(*a, t=val, v=var):
        main.itemconfigure(t, text=str(v.get()))
    try: var.trace_add('write', show_value)
    except Exception: pass
    sc = tk.Scale(main, from_=lo, to=hi, orient='horizontal', variable=var, bg=CARD, fg=FG, activebackground=PINK, troughcolor=CARD_HI, sliderrelief='flat', relief='flat', bd=0, highlightthickness=0, sliderlength=16, width=10)
    # The value is printed at the right of the label, so the scale's own
    # number would only duplicate it.
    style(sc); sc.configure(showvalue=0); sc.place(x=SX + 542, y=SY + dy + 16, width=300, height=24)
grade_row(362, 'Brightness / Exposure (x100)', bright_var, 50, 200)
grade_row(404, 'Contrast (x100)', contr_var, 50, 150)
grade_row(446, 'Saturation (x100)', sat_var, 0, 200)
grade_row(488, 'Sharpness (x100, max 90)', sharp_var, 0, 90)
grade_row(530, 'Lift / Blacks (x100)', lift_var, -5, 10)
main.create_text(SX + 542, SY + 576, text='Colour Balance R / G / B (x100)', fill=SUB, font=('Segoe UI', 9), anchor='nw', tags=SV)
for i, v in enumerate((balr_var, balg_var, balb_var)):
    e = tk.Entry(main, textvariable=v, bg=CARD, fg=FG, insertbackground=FG, relief='flat', bd=0, highlightthickness=0, font=('Segoe UI', 10))
    style(e); e.place(x=SX + 542 + i * 102, y=SY + 592, width=94, height=24)
group_head(SX, 500, 48, 'Display & Frame Rate')
y = 68
row(y, 'Max FPS (default 30)', spin(fps_var, 15, 240)); y += 34
row(y, 'Display Mode', dropdown(disp_var, 'Fullscreen (F11)', 'Borderless', 'Windowed')); y += 34
row(y, 'Resolution', dropdown(res_var, *RESOLUTIONS)); y += 34
row(y, 'Render Scale', dropdown(render_var, *RENDER_SCALES)); y += 34
row(y, 'Preset', dropdown(preset_var, 'Memory-Safe Balanced', 'Low Memory', 'Performance')); y += 34
group_head(SX, 500, 242, 'Memory & Input')
y = 264
row(y, 'Ambient Lighting (x100)', tk.Scale(main, from_=0, to=150, orient='horizontal', variable=amb_var, bg=CARD, fg=FG, activebackground=PINK, troughcolor=CARD_HI, sliderrelief='flat', relief='flat', bd=0, highlightthickness=0, sliderlength=16, width=10)); y += 40
row(y, 'Texture Budget (MB)', spin(tex_var, 512, 4096, 512)); y += 34
row(y, 'Texture Room (%)', spin(room_var, 50, 95)); y += 34
row(y, 'Card Windows (MB)', spin(cardw_var, 128, 2048, 128)); y += 34
row(y, 'Pipeline Wait (ms)', spin(pipe_var, 0, 50)); y += 34
row(y, 'Mouse Sensitivity (x0.01)', spin(sens_var, 1, 20)); y += 34
CheckOpts = dict(bg=SBG, fg=FG, activebackground=SBG, activeforeground=FG, selectcolor=CARD, bd=0, highlightthickness=0, font=('Segoe UI', 10))
tk.Checkbutton(main, text='Invert Mouse Y', variable=inv_var, **CheckOpts).place(x=SX + 250, y=SY + y)
tk.Checkbutton(main, text='Mouse Capture on Start', variable=cap_var, **CheckOpts).place(x=SX + 408, y=SY + y); y += 34
canvas_button(SX, SY + y, 160, 40, 'Save Settings', PINK, '#f472b6', lambda: (collect(), messagebox.showinfo('Lator', 'Settings saved.')), ('Segoe UI', 10, 'bold'), SV, kind='primary')
def reset():
    global S; S = dict(DEF); save(S)
    fps_var.set(30); disp_var.set(DEF['display']); res_var.set(DEF['resolution']); render_var.set(DEF['render_scale']); preset_var.set(DEF['preset']); amb_var.set(80)
    tex_var.set(2048); room_var.set(85); cardw_var.set(512); pipe_var.set(8); sens_var.set(6); inv_var.set(0); cap_var.set(0)
    bright_var.set(135); contr_var.set(115); sat_var.set(140); sharp_var.set(70); lift_var.set(3); balr_var.set(100); balg_var.set(100); balb_var.set(100)
    folder_var.set(DEF['game_folder']); main.itemconfigure(tune_note, text='Defaults restored. Click Save Settings to keep them, then LAUNCH.')
canvas_button(SX + 174, SY + y, 180, 40, 'Reset to Defaults', CARD, CARD_HI, reset, ('Segoe UI', 10), SV)
main.create_text(SX, SY + y + 54, text='Defaults: Max FPS 30, Fullscreen (F11), Native (Screen), Render 0.50, Memory-Safe Balanced, Texture 2048 MB / Room 85%, Cards 512 MB, Pipeline Wait 8 ms, Brightness 1.35, Contrast 1.15, Saturation 1.40, Sharpness 0.30, Lift 0.03, Balance 1.00/1.00/1.00.', fill='#f0e1f0', font=('Segoe UI', 9), anchor='nw', width=500, tags=SV)
settings_widgets = [wdg for wdg in main.winfo_children() if wdg not in games_widgets]
settings_places = {wdg: {k: v for k, v in wdg.place_info().items() if k in ('x', 'y', 'width', 'height')} for wdg in settings_widgets}
show(True)
root.mainloop()
