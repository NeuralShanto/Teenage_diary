#!/usr/bin/env python3
"""
Teenagers - Digital Diary (UI improvements)
- Single-file Tkinter app with sqlite3 (diary.db)
- Improved UI: gradient background, fonts, spacing, fade-in, sliding quote, hover effects, "saved" animation
- No external packages required

FIX NOTE: the app now uses ONE persistent root window (App) and swaps
LoginFrame / MainFrame in and out of it, instead of creating multiple
tk.Tk() instances. Creating more than one Tk() root and only calling
.mainloop() on the first one meant the real event loop wasn't properly
running for the main diary screen, which is why keyboard input into the
text box was silently dropped even though some button clicks still
worked. A single persistent root + one mainloop() call fixes this.
"""
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog, font
import sqlite3
import os
import secrets
import hashlib
import binascii
from datetime import date, datetime
import random
import time
import sys

# ---------- Windows DPI fix ----------
# Without this, on Windows displays set to 125%/150% scaling, Tkinter
# windows get auto-scaled/cropped by the OS instead of rendering at their
# real size, which causes labels/buttons to appear cut off or shifted.
if sys.platform == "win32":
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass

DB_PATH = "diary.db"

# ---------- Security helpers (unchanged) ----------
def hash_password(password: str, salt: bytes = None):
    if salt is None:
        salt = secrets.token_bytes(16)
    pwd = password.encode('utf-8')
    dk = hashlib.pbkdf2_hmac('sha256', pwd, salt, 200_000)
    return binascii.hexlify(dk).decode('ascii'), binascii.hexlify(salt).decode('ascii')

def verify_password(password: str, salt_hex: str, hash_hex: str) -> bool:
    salt = binascii.unhexlify(salt_hex.encode('ascii'))
    new_hash, _ = hash_password(password, salt)
    return secrets.compare_digest(new_hash, hash_hex)

# ---------- Database (unchanged) ----------
def init_db():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY,
        username TEXT UNIQUE NOT NULL,
        pwd_hash TEXT NOT NULL,
        salt TEXT NOT NULL,
        created_at TEXT NOT NULL
    )""")
    cur.execute("""
    CREATE TABLE IF NOT EXISTS entries (
        id INTEGER PRIMARY KEY,
        user_id INTEGER NOT NULL,
        entry_date TEXT NOT NULL,
        content TEXT,
        mood TEXT,
        created_at TEXT NOT NULL,
        FOREIGN KEY(user_id) REFERENCES users(id)
    )""")
    cur.execute("""
    CREATE TABLE IF NOT EXISTS contacts (
        id INTEGER PRIMARY KEY,
        user_id INTEGER NOT NULL,
        name TEXT,
        phone TEXT,
        note TEXT,
        created_at TEXT NOT NULL,
        FOREIGN KEY(user_id) REFERENCES users(id)
    )""")
    cur.execute("""
    CREATE TABLE IF NOT EXISTS goals (
        id INTEGER PRIMARY KEY,
        user_id INTEGER NOT NULL,
        goal_text TEXT,
        done INTEGER DEFAULT 0,
        created_at TEXT NOT NULL,
        FOREIGN KEY(user_id) REFERENCES users(id)
    )""")
    conn.commit()
    conn.close()

def create_user(username, password):
    pwd_hash, salt = hash_password(password)
    created = datetime.utcnow().isoformat()
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    try:
        cur.execute("INSERT INTO users (username, pwd_hash, salt, created_at) VALUES (?, ?, ?, ?)",
                    (username, pwd_hash, salt, created))
        conn.commit()
        uid = cur.lastrowid
    except sqlite3.IntegrityError:
        conn.close()
        return None
    conn.close()
    return uid

def get_user_by_username(username):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT id, username, pwd_hash, salt FROM users WHERE username = ?", (username,))
    row = cur.fetchone()
    conn.close()
    return row

def save_entry(user_id, entry_date, content, mood):
    now = datetime.utcnow().isoformat()
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT id FROM entries WHERE user_id=? AND entry_date=?", (user_id, entry_date))
    row = cur.fetchone()
    if row:
        cur.execute("UPDATE entries SET content=?, mood=?, created_at=? WHERE id=?",
                    (content, mood, now, row[0]))
    else:
        cur.execute("INSERT INTO entries (user_id, entry_date, content, mood, created_at) VALUES (?, ?, ?, ?, ?)",
                    (user_id, entry_date, content, mood, now))
    conn.commit()
    conn.close()

def load_entry(user_id, entry_date):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT content, mood FROM entries WHERE user_id=? AND entry_date=?", (user_id, entry_date))
    row = cur.fetchone()
    conn.close()
    return row if row else ("", "")

def add_contact(user_id, name, phone, note=""):
    now = datetime.utcnow().isoformat()
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("INSERT INTO contacts (user_id, name, phone, note, created_at) VALUES (?, ?, ?, ?, ?)",
                (user_id, name, phone, note, now))
    conn.commit()
    conn.close()

def list_contacts(user_id):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT id, name, phone, note FROM contacts WHERE user_id=? ORDER BY id DESC", (user_id,))
    rows = cur.fetchall()
    conn.close()
    return rows

def delete_contact(contact_id):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("DELETE FROM contacts WHERE id=?", (contact_id,))
    conn.commit()
    conn.close()

def add_goal(user_id, text):
    now = datetime.utcnow().isoformat()
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("INSERT INTO goals (user_id, goal_text, done, created_at) VALUES (?, ?, 0, ?)",
                (user_id, text, now))
    conn.commit()
    conn.close()

def list_goals(user_id):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT id, goal_text, done FROM goals WHERE user_id=? ORDER BY id DESC", (user_id,))
    rows = cur.fetchall()
    conn.close()
    return rows

def toggle_goal_done(goal_id, done):
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("UPDATE goals SET done=? WHERE id=?", (1 if done else 0, goal_id))
    conn.commit()
    conn.close()

# ---------- Visual/UX helpers ----------
def draw_vertical_gradient(canvas, width, height, color1, color2, steps=100):
    def hex_to_rgb(h):
        h = h.lstrip('#')
        return tuple(int(h[i:i+2], 16) for i in (0, 2, 4))
    def rgb_to_hex(r,g,b):
        return f'#{r:02x}{g:02x}{b:02x}'
    r1,g1,b1 = hex_to_rgb(color1)
    r2,g2,b2 = hex_to_rgb(color2)
    for i in range(steps):
        t = i / (steps - 1)
        r = int(r1 + (r2 - r1) * t)
        g = int(g1 + (g2 - g1) * t)
        b = int(b1 + (b2 - b1) * t)
        y0 = int((i/steps) * height)
        y1 = int(((i+1)/steps) * height)
        canvas.create_rectangle(0, y0, width, y1, outline="", fill=rgb_to_hex(r,g,b))

def fade_in(window, steps=12, delay=25):
    try:
        window.attributes('-alpha', 0.0)
        def step(i=0):
            a = (i+1) / steps
            window.attributes('-alpha', a)
            if i+1 < steps:
                window.after(delay, step, i+1)
        step()
    except Exception:
        pass

def slide_in_widget(canvas, window_id, from_x, to_x, duration=400):
    frames = max(6, int(duration / 25))
    delta = (to_x - from_x) / frames
    def step(i=0):
        x = from_x + delta * i
        canvas.coords(window_id, x, 20)
        if i+1 <= frames:
            canvas.after(25, step, i+1)
    step()

def add_hover_style(widget, normal_bg, hover_bg):
    def on_enter(e):
        try:
            widget.configure(background=hover_bg)
        except Exception:
            try:
                widget.configure(style="Hover.TButton")
            except Exception:
                pass
    def on_leave(e):
        try:
            widget.configure(background=normal_bg)
        except Exception:
            try:
                widget.configure(style="TButton")
            except Exception:
                pass
    widget.bind("<Enter>", on_enter)
    widget.bind("<Leave>", on_leave)

# ---------- App configuration ----------
PASTEL1 = "#F4F7FB"
PASTEL2 = "#EAF7F0"
ACCENT = "#4F9D69"
ACCENT_DARK = "#3D7F53"
SECONDARY = "#4A90D9"
SECONDARY_DARK = "#3574B5"
DANGER = "#D9534F"
TEXT_DARK = "#2B2B2B"
TEXT_MUTED = "#5B6B63"
CARD_BORDER = "#D8E6DC"

# These get filled in once the root window exists (font.families() needs a root)
FONT_NAME = "Helvetica"
TITLE_FONT = (FONT_NAME, 28, "bold")
HEADER_FONT = (FONT_NAME, 19, "bold")
MAIN_FONT = (FONT_NAME, 15)
SMALL_FONT = (FONT_NAME, 13)
BUTTON_FONT = (FONT_NAME, 14, "bold")

QUOTES = [
    "You are stronger than you know.",
    "Small steps are still progress.",
    "Give yourself permission to rest.",
    "Mistakes are proof you are trying.",
    "You matter — not because of what you do, but because of who you are."
]

MOODS = [("😊", "Happy"), ("😐", "Neutral"), ("😢", "Sad"), ("😡", "Angry")]

# ---------- Root application (single persistent window) ----------
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        # Force Tk to use a fixed, neutral point-to-pixel ratio instead of
        # auto-scaling fonts/widgets to match Windows' display scale setting
        # (e.g. 125%/150%). Without this, text and buttons render larger
        # than the fixed-pixel canvas layout expects, causing content to
        # spill outside its slot and look "cut off" or missing.
        try:
            self.tk.call('tk', 'scaling', 1.0)
        except Exception:
            pass
        global FONT_NAME, TITLE_FONT, HEADER_FONT, MAIN_FONT, SMALL_FONT, BUTTON_FONT
        FONT_NAME = "Segoe UI" if "Segoe UI" in font.families() else "Helvetica"
        TITLE_FONT = (FONT_NAME, 28, "bold")
        HEADER_FONT = (FONT_NAME, 19, "bold")
        MAIN_FONT = (FONT_NAME, 15)
        SMALL_FONT = (FONT_NAME, 13)
        BUTTON_FONT = (FONT_NAME, 14, "bold")

        self.title("Teen Diary")
        self._setup_style()
        self.current_frame = None
        self.show_login()

    def _setup_style(self):
        style = ttk.Style(self)
        style.theme_use('clam')
        style.configure("Page.TFrame", background=PASTEL2)
        style.configure("Card.TFrame", background="#ffffff", relief="flat")
        style.configure("TLabel", background="#ffffff", font=MAIN_FONT, foreground=TEXT_DARK)
        style.configure("Title.TLabel", background="#ffffff", font=TITLE_FONT, foreground=TEXT_DARK)
        style.configure("Header.TLabel", background="#ffffff", font=HEADER_FONT, foreground=ACCENT_DARK)
        style.configure("Small.TLabel", background="#ffffff", font=SMALL_FONT, foreground=TEXT_MUTED)

        style.configure("TEntry", padding=8, font=MAIN_FONT)
        style.configure("TRadiobutton", background="#ffffff", font=MAIN_FONT)
        style.configure("Page.TRadiobutton", background=PASTEL2, font=MAIN_FONT)

        # Primary action button (green)
        style.configure("TButton", padding=(14,8), background=ACCENT, foreground="#ffffff", font=BUTTON_FONT, borderwidth=0)
        style.map("TButton",
                  foreground=[('active', '#ffffff')],
                  background=[('active', ACCENT_DARK)])
        style.configure("Hover.TButton", background=ACCENT_DARK)

        # Secondary action button (blue) — used for Save Entry
        style.configure("Save.TButton", padding=(18,12), background=SECONDARY, foreground="#ffffff", font=(FONT_NAME, 17, "bold"), borderwidth=0)
        style.map("Save.TButton",
                  foreground=[('active', '#ffffff')],
                  background=[('active', SECONDARY_DARK)])

        # Danger button (red) — used for delete actions
        style.configure("Danger.TButton", padding=(14,8), background=DANGER, foreground="#ffffff", font=BUTTON_FONT, borderwidth=0)
        style.map("Danger.TButton",
                  foreground=[('active', '#ffffff')],
                  background=[('active', "#B8433F")])

        style.configure("Entry.TEntry", padding=8)
        style.configure("TSeparator", background=CARD_BORDER)
        self.configure(background=PASTEL2)

    def clear_frame(self):
        if self.current_frame is not None:
            self.current_frame.destroy()
            self.current_frame = None

    def show_login(self):
        self.clear_frame()
        self.geometry("540x520")
        self.minsize(460, 460)
        self.resizable(True, True)
        self.title("Teen Diary — Login")
        frame = LoginFrame(self)
        frame.pack(fill="both", expand=True)
        self.current_frame = frame
        fade_in(self)

    def show_main(self, user_id, username):
        self.clear_frame()
        self.geometry("1180x800")
        self.minsize(980, 680)
        self.resizable(True, True)
        self.title(f"Teen Diary — {username}")
        frame = MainFrame(self, user_id, username)
        frame.pack(fill="both", expand=True)
        self.current_frame = frame
        fade_in(self)

    def logout(self):
        if messagebox.askyesno("Log out", "Are you sure you want to log out?"):
            self.show_login()

# ---------- Login screen (now a Frame, not its own Tk root) ----------
class LoginFrame(ttk.Frame):
    def __init__(self, app):
        super().__init__(app, style="Page.TFrame")
        self.app = app
        # Outer frame fills the whole window and centers the card inside it,
        # so it always looks right regardless of window size or DPI scaling.
        self.frm = ttk.Frame(self, padding=32, style="Card.TFrame")
        self.frm.place(relx=0.5, rely=0.5, anchor="center")
        self._build_widgets()

    def _build_widgets(self):
        ttk.Label(self.frm, text="📔 Teen Diary", style="Title.TLabel").grid(column=0, row=0, pady=(0,6))
        ttk.Label(self.frm, text="A safe place to write", font=(FONT_NAME,15,"italic"), background="#ffffff", foreground=TEXT_MUTED).grid(column=0, row=1, pady=(0,22))

        ttk.Label(self.frm, text="Username", font=(FONT_NAME,15,"bold")).grid(column=0, row=2, sticky="w")
        self.username = ttk.Entry(self.frm, width=26, font=MAIN_FONT)
        self.username.grid(column=0, row=3, pady=(4,14), ipady=4)

        ttk.Label(self.frm, text="Password", font=(FONT_NAME,15,"bold")).grid(column=0, row=4, sticky="w")
        self.password = ttk.Entry(self.frm, width=26, show="*", font=MAIN_FONT)
        self.password.grid(column=0, row=5, pady=(4,20), ipady=4)

        btn_frame = ttk.Frame(self.frm, style="Card.TFrame")
        btn_frame.grid(column=0, row=6, sticky="ew")
        self.btn_login = ttk.Button(btn_frame, text="Login", command=self.do_login)
        self.btn_login.pack(side="left", fill="x", expand=True)
        self.btn_signup = ttk.Button(btn_frame, text="Create account", command=self.do_signup)
        self.btn_signup.pack(side="left", padx=(10,0))

        add_hover_style(self.btn_login, "#ffffff", ACCENT_DARK)
        add_hover_style(self.btn_signup, "#ffffff", ACCENT_DARK)

        # let Enter key submit login for convenience
        self.password.bind("<Return>", lambda e: self.do_login())
        self.username.focus_set()

    def do_signup(self):
        u = self.username.get().strip()
        p = self.password.get().strip()
        if not u or not p:
            messagebox.showinfo("Missing", "Please provide username and password")
            return
        if get_user_by_username(u):
            messagebox.showerror("Exists", "Username already taken.")
            return
        uid = create_user(u, p)
        if uid:
            messagebox.showinfo("Created", "Account created. You can log in now.")
        else:
            messagebox.showerror("Error", "Could not create account.")

    def do_login(self):
        u = self.username.get().strip()
        p = self.password.get().strip()
        if not u or not p:
            messagebox.showinfo("Missing", "Please provide username and password")
            return
        row = get_user_by_username(u)
        if not row:
            messagebox.showerror("Login failed", "No such user.")
            return
        uid, _, hash_hex, salt_hex = row
        if verify_password(p, salt_hex, hash_hex):
            self.app.show_main(uid, u)
        else:
            messagebox.showerror("Login failed", "Incorrect password.")

# ---------- Main diary screen (now a Frame, not its own Tk root) ----------
class MainFrame(ttk.Frame):
    def __init__(self, app, user_id, username):
        super().__init__(app, style="Page.TFrame")
        self.app = app
        self.user_id = user_id
        self.username = username

        self.header_frame = ttk.Frame(self, padding=16, style="Card.TFrame")
        self.header_frame.pack(fill="x", side="top")
        sep = ttk.Separator(self, orient="horizontal")
        sep.pack(fill="x", side="top")
        self.main_frame = ttk.Frame(self, padding=16, style="Page.TFrame")
        self.main_frame.pack(fill="both", expand=True, side="top")

        self._build_header()
        self._build_main()
        self.after(300, self.animate_quote)

    def _build_header(self):
        left = ttk.Frame(self.header_frame, style="Card.TFrame")
        left.pack(side="left", anchor="w", padx=(10,20), pady=(4,4))
        ttk.Label(left, text=f"👋 Welcome, {self.username}", style="Title.TLabel").pack(anchor="w")
        ttk.Label(left, text="A calm place for your thoughts", style="Small.TLabel").pack(anchor="w")

        right = ttk.Frame(self.header_frame, style="Card.TFrame")
        right.pack(side="right", anchor="e", padx=(20,10), pady=(4,4))
        self.btn_contacts = ttk.Button(right, text="🆘 Emergency Contacts", command=self.open_contacts)
        self.btn_logout = ttk.Button(right, text="🚪 Log out", command=self.logout)
        self.btn_contacts.pack(side="right", padx=(0,10))
        self.btn_logout.pack(side="right")
        add_hover_style(self.btn_contacts, "#ffffff", ACCENT_DARK)
        add_hover_style(self.btn_logout, "#ffffff", ACCENT_DARK)

        self.quote_canvas = tk.Canvas(self.header_frame, width=900, height=50, background="#ffffff", highlightthickness=0)
        self.quote_canvas.pack(side="bottom", pady=(10,0), fill="x")
        self.quote_text_var = tk.StringVar(value=random.choice(QUOTES))
        quote_label = ttk.Label(self.quote_canvas, textvariable=self.quote_text_var, font=(FONT_NAME, 15, "italic"), background="#ffffff", foreground=ACCENT_DARK)
        self.quote_window = self.quote_canvas.create_window(-500, 24, window=quote_label)

    def animate_quote(self):
        self.quote_text_var.set(random.choice(QUOTES))
        slide_in_widget(self.quote_canvas, self.quote_window, from_x=-400, to_x=360, duration=600)
        self.after(6000, self.animate_quote)

    def _build_main(self):
        main = self.main_frame
        left = ttk.Frame(main, style="Page.TFrame")
        left.pack(side="left", fill="both", expand=True, padx=(0,16))
        right = ttk.Frame(main, width=380, style="Page.TFrame")
        right.pack(side="right", fill="y")
        right.pack_propagate(False)

        date_frame = ttk.Frame(left, style="Page.TFrame")
        date_frame.pack(anchor="w", fill="x", pady=(0,10))
        ttk.Label(date_frame, text="📅 Date:", font=(FONT_NAME,17,"bold"), background=PASTEL2).pack(side="left")
        self.date_var = tk.StringVar(value=date.today().isoformat())
        self.date_entry = ttk.Entry(date_frame, textvariable=self.date_var, width=14, font=MAIN_FONT)
        self.date_entry.pack(side="left", padx=(10,8), ipady=3)
        ttk.Button(date_frame, text="Load", command=self.load_for_date).pack(side="left")

        text_border = tk.Frame(left, background=ACCENT, bd=0)
        text_border.pack(fill="both", expand=True)
        inner_border = tk.Frame(text_border, background="#ffffff")
        inner_border.pack(fill="both", expand=True, padx=2, pady=2)
        self.text = tk.Text(inner_border, height=16, wrap="word", font=(FONT_NAME,16), relief="flat", bd=0, padx=14, pady=12, takefocus=1, insertwidth=2)
        self.text.pack(fill="both", expand=True)
        # extra safety net: clicking anywhere in the box always grabs keyboard focus
        self.text.bind("<Button-1>", lambda e: self.text.focus_set())

        mood_frame = ttk.Frame(left, style="Page.TFrame")
        mood_frame.pack(anchor="w", pady=(14,10), fill="x")
        ttk.Label(mood_frame, text="Mood:", font=(FONT_NAME,17,"bold"), background=PASTEL2).pack(side="left", padx=(0,10))
        self.mood_var = tk.StringVar(value="")
        for em, label in MOODS:
            rb = ttk.Radiobutton(mood_frame, text=f"{em} {label}", variable=self.mood_var, value=label, style="Page.TRadiobutton")
            rb.pack(side="left", padx=8)

        save_btn = ttk.Button(left, text="💾 Save Entry", command=self.save_current_entry, style="Save.TButton")
        save_btn.pack(pady=(6,0), ipadx=10, ipady=2)
        add_hover_style(save_btn, "#ffffff", SECONDARY_DARK)
        self._toast = ttk.Label(left, text="Saved!", font=(FONT_NAME, 17, "bold"), background="#DFF2E1", foreground="#1A6A3D")
        self._toast.place_forget()

        goals_card = ttk.Frame(right, style="Card.TFrame", padding=14)
        goals_card.pack(fill="x", pady=(0,14))
        ttk.Label(goals_card, text="🎯 Daily Goals", style="Header.TLabel").pack(anchor="w", pady=(0,8))
        self.goal_entry = ttk.Entry(goals_card, width=28, font=MAIN_FONT)
        self.goal_entry.pack(anchor="w", pady=(0,8), fill="x", ipady=3)
        ttk.Button(goals_card, text="+ Add Goal", command=self.add_goal_action).pack(anchor="w", fill="x")
        self.goals_box = tk.Listbox(goals_card, height=6, font=(FONT_NAME,14), relief="flat",
                                     selectbackground=ACCENT, selectforeground="#ffffff",
                                     highlightthickness=1, highlightbackground=CARD_BORDER)
        self.goals_box.pack(fill="x", pady=(10,0))
        self.goals_box.bind("<Double-Button-1>", self.toggle_goal)

        entries_card = ttk.Frame(right, style="Card.TFrame", padding=14)
        entries_card.pack(fill="both", expand=True)
        ttk.Label(entries_card, text="📖 Past Entries", style="Header.TLabel").pack(anchor="w", pady=(0,8))
        self.entries_list = tk.Listbox(entries_card, height=10, font=(FONT_NAME,14), relief="flat",
                                        selectbackground=SECONDARY, selectforeground="#ffffff",
                                        highlightthickness=1, highlightbackground=CARD_BORDER)
        self.entries_list.pack(fill="both", expand=True)
        self.entries_list.bind("<<ListboxSelect>>", self.on_select_past_entry)

        self.load_for_date()
        self.refresh_goals()
        self.refresh_entries_list()

        # make sure typing works immediately on the diary text box
        self.text.focus_set()

    def logout(self):
        self.app.logout()

    def load_for_date(self):
        d = self.date_var.get().strip()
        try:
            _ = date.fromisoformat(d)
        except Exception:
            messagebox.showerror("Bad date", "Please use YYYY-MM-DD format")
            return
        content, mood = load_entry(self.user_id, d)
        self.text.delete("1.0", "end")
        self.text.insert("1.0", content)
        self.mood_var.set(mood)
        self.refresh_entries_list()
        self.text.focus_set()

    def save_current_entry(self):
        d = self.date_var.get().strip()
        content = self.text.get("1.0", "end").strip()
        mood = self.mood_var.get()
        try:
            _ = date.fromisoformat(d)
        except Exception:
            messagebox.showerror("Bad date", "Please use YYYY-MM-DD format")
            return
        save_entry(self.user_id, d, content, mood)
        self.show_toast("Saved ✓")
        self.refresh_entries_list()

    def show_toast(self, text, duration=1400):
        self._toast.config(text=text)
        self._toast.place(relx=0.02, rely=0.78)
        self._toast.lift()
        def hide():
            self._toast.place_forget()
        self.after(duration, hide)

    def open_contacts(self):
        ContactsWindow(self.app, self.user_id)

    def add_goal_action(self):
        txt = self.goal_entry.get().strip()
        if not txt:
            return
        add_goal(self.user_id, txt)
        self.goal_entry.delete(0, "end")
        self.refresh_goals()

    def refresh_goals(self):
        self.goals_box.delete(0, "end")
        for gid, txt, done in list_goals(self.user_id):
            mark = "✔️ " if done else "▫️ "
            self.goals_box.insert("end", f"{gid}::{mark}{txt}")

    def toggle_goal(self, event):
        sel = self.goals_box.curselection()
        if not sel:
            return
        entry = self.goals_box.get(sel[0])
        gid = int(entry.split("::", 1)[0])
        done = 0 if "✔️" in entry else 1
        toggle_goal_done(gid, done)
        self.refresh_goals()

    def refresh_entries_list(self):
        self.entries_list.delete(0, "end")
        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        cur.execute("SELECT entry_date, mood FROM entries WHERE user_id=? ORDER BY entry_date DESC LIMIT 100", (self.user_id,))
        rows = cur.fetchall()
        conn.close()
        for rdate, mood in rows:
            display = f"{rdate} {'- ' + mood if mood else ''}"
            self.entries_list.insert("end", display)

    def on_select_past_entry(self, event):
        sel = self.entries_list.curselection()
        if not sel:
            return
        text = self.entries_list.get(sel[0])
        rdate = text.split()[0]
        self.date_var.set(rdate)
        self.load_for_date()

class ContactsWindow(tk.Toplevel):
    def __init__(self, parent, user_id):
        super().__init__(parent)
        self.user_id = user_id
        self.title("Emergency Contacts")
        self.geometry("560x460")
        self.minsize(480, 380)
        self.resizable(True, True)
        self.configure(background=PASTEL2)
        self.container = ttk.Frame(self, padding=20, style="Card.TFrame")
        self.container.pack(fill="both", expand=True, padx=16, pady=16)
        self._build_widgets()
        fade_in(self)

    def _build_widgets(self):
        ttk.Label(self.container, text="🆘 Emergency Contacts", style="Title.TLabel").pack(anchor="w", pady=(0,4))
        ttk.Label(self.container, text="Trusted adults and helplines you can reach out to.", style="Small.TLabel").pack(anchor="w", pady=(0,12))
        self.listbox = tk.Listbox(self.container, width=60, height=10, font=(FONT_NAME,15), relief="flat",
                                   selectbackground=ACCENT, selectforeground="#ffffff",
                                   highlightthickness=1, highlightbackground=CARD_BORDER)
        self.listbox.pack(fill="both", expand=True, pady=(0,12))
        btns = ttk.Frame(self.container, style="Card.TFrame")
        btns.pack(fill="x", pady=(0,10))
        self.btn_add = ttk.Button(btns, text="+ Add Contact", command=self.add_contact)
        self.btn_del = ttk.Button(btns, text="🗑 Delete Selected", command=self.delete_selected, style="Danger.TButton")
        self.btn_add.pack(side="left")
        self.btn_del.pack(side="left", padx=(10,0))
        ttk.Label(self.container, text="💡 Tip: store trusted adult/helpline numbers here.", style="Small.TLabel").pack(anchor="w")
        self.refresh_contacts()

    def refresh_contacts(self):
        self.listbox.delete(0, "end")
        for cid, name, phone, note in list_contacts(self.user_id):
            display = f"{cid}:: {name} — {phone} {('(' + note + ')') if note else ''}"
            self.listbox.insert("end", display)

    def add_contact(self):
        name = simpledialog.askstring("Name", "Contact name:", parent=self)
        if not name:
            return
        phone = simpledialog.askstring("Phone", "Phone number:", parent=self)
        note = simpledialog.askstring("Note", "Optional note:", parent=self)
        add_contact(self.user_id, name, phone, note or "")
        self.refresh_contacts()

    def delete_selected(self):
        sel = self.listbox.curselection()
        if not sel:
            return
        entry = self.listbox.get(sel[0])
        cid = int(entry.split("::", 1)[0])
        if messagebox.askyesno("Confirm", "Delete this contact?"):
            delete_contact(cid)
            self.refresh_contacts()

# ---------- Run ----------
if __name__ == "__main__":
    init_db()
    app = App()
    app.mainloop()