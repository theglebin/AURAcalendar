import os, sqlite3, calendar, uuid, datetime
from pathlib import Path
from kivy.app import App
from kivy.metrics import dp
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.graphics import Color, RoundedRectangle, Rectangle, Ellipse, Line
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.button import Button
from kivy.uix.textinput import TextInput
from kivy.uix.spinner import Spinner
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.image import Image
from kivy.uix.widget import Widget
from kivy.uix.filechooser import FileChooserListView
from kivy.core.audio import SoundLoader

APP_NAME = "AURAcalendar"
CATEGORIES = {
    "work": ("Работа", "#C9A878"), "personal": ("Личное", "#8D9BC7"),
    "health": ("Здоровье", "#82B79B"), "family": ("Семья", "#C58B9B"),
    "other": ("Другое", "#9A9AA4")
}
THEMES = {
    "graphite": ("#0B0B0D", "#17171B", "#D4B895", "#F2EEE8"),
    "midnight": ("#0A0E1A", "#151C2D", "#9CB7E8", "#EEF2FA"),
    "forest": ("#0A0F0B", "#17231A", "#A5C69A", "#EEF4EC"),
    "rose": ("#0F0A0B", "#25171B", "#D9A0A8", "#F8ECEE"),
    "amber": ("#0F0C08", "#261E13", "#D8B16E", "#F6F0E4"),
    "light": ("#F5F3EF", "#FFFFFF", "#92734D", "#242321"),
}
MONTHS = ["Январь","Февраль","Март","Апрель","Май","Июнь","Июль","Август","Сентябрь","Октябрь","Ноябрь","Декабрь"]
WD = ["Пн","Вт","Ср","Чт","Пт","Сб","Вс"]

def build_repeat_dates(start, rule, horizon_days=365):
    """Return occurrence dates; monthly repeats keep the original day when possible."""
    dates=[start]
    if not rule:
        return dates
    cursor=start
    anchor_day=start.day
    limit=start+datetime.timedelta(days=horizon_days)
    for _ in range(horizon_days+1):
        if rule=="daily":
            cursor+=datetime.timedelta(days=1)
        elif rule=="weekdays":
            cursor+=datetime.timedelta(days=1)
            while cursor.weekday()>4:
                cursor+=datetime.timedelta(days=1)
        elif rule=="weekly":
            cursor+=datetime.timedelta(days=7)
        elif rule=="monthly":
            month=cursor.month+1
            year=cursor.year
            if month>12:
                month=1; year+=1
            cursor=cursor.replace(year=year,month=month,day=min(anchor_day,calendar.monthrange(year,month)[1]))
        else:
            break
        if cursor>limit:
            break
        dates.append(cursor)
    return dates


def parse_color(h):
    h=h.lstrip("#")
    return tuple(int(h[i:i+2],16)/255 for i in (0,2,4)) + (1,)

class AURAButton(Button):
    def __init__(self, bg="#202024", fg="#F2EEE8", **kwargs):
        super().__init__(**kwargs)
        self.background_normal = ""
        self.background_down = ""
        self.background_color = parse_color(bg)
        self.color = parse_color(fg)
        self.font_size = "14sp"
        self.size_hint_y = None
        self.height = dp(44)

class AuraMark(Widget):
    """Minimal orbital AURA emblem for the first-launch welcome screen."""
    def __init__(self, accent="#D4B895", **kwargs):
        super().__init__(**kwargs)
        self.accent = accent
        self.bind(pos=self.redraw, size=self.redraw)
        self.redraw()

    def redraw(self, *_):
        self.canvas.clear()
        cx, cy = self.center
        radius = min(self.width, self.height) * .34
        with self.canvas:
            Color(*parse_color(self.accent)[:3], .10)
            Ellipse(pos=(cx-radius*.72, cy-radius*.72), size=(radius*1.44, radius*1.44))
            Color(*parse_color(self.accent)[:3], .78)
            Line(circle=(cx, cy, radius*1.32), width=1.15)
            Color(*parse_color(self.accent)[:3], .36)
            Line(circle=(cx, cy, radius*.96), width=1.0)
            Color(*parse_color(self.accent)[:3], .92)
            Ellipse(pos=(cx-radius*.40, cy-radius*.40), size=(radius*.80, radius*.80))
            Color(*parse_color(self.accent)[:3], .18)
            Ellipse(pos=(cx-radius*.25, cy-radius*.25), size=(radius*.50, radius*.50))
            Color(*parse_color(self.accent)[:3], 1)
            Ellipse(pos=(cx-radius*.065, cy-radius*.065), size=(radius*.13, radius*.13))
            # Four orbiting points create a calm, celestial signature.
            for angle, scale in ((0, 1.32), (90, 1.32), (180, 1.32), (270, 1.32)):
                import math
                a = math.radians(angle)
                x = cx + math.cos(a)*radius*scale
                y = cy + math.sin(a)*radius*scale
                Ellipse(pos=(x-dp(3), y-dp(3)), size=(dp(6), dp(6)))


class AURAApp(App):
    def build(self):
        self.title = APP_NAME
        self.data_dir = Path(self.user_data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = self.data_dir / "aura.sqlite3"
        self.conn = sqlite3.connect(str(self.db_path))
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("""CREATE TABLE IF NOT EXISTS events(
            id TEXT PRIMARY KEY, date TEXT NOT NULL, time TEXT NOT NULL,
            title TEXT NOT NULL, note TEXT DEFAULT '', category TEXT DEFAULT 'work',
            sound TEXT DEFAULT 'chime', image TEXT DEFAULT '', repeat_rule TEXT DEFAULT '')""")
        self.conn.execute("""CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT)""")
        # Миграции выполняются без удаления старых событий.
        cols = {r[1] for r in self.conn.execute("PRAGMA table_info(events)").fetchall()}
        migrations = {
            "reminder": "INTEGER NOT NULL DEFAULT -1",
            "series_id": "TEXT NOT NULL DEFAULT ''",
            "reminder_sent": "INTEGER NOT NULL DEFAULT 0",
            "android_scheduled": "INTEGER NOT NULL DEFAULT 0",
        }
        for column, definition in migrations.items():
            if column not in cols:
                self.conn.execute(f"ALTER TABLE events ADD COLUMN {column} {definition}")
        self.conn.execute("CREATE INDEX IF NOT EXISTS idx_events_date_time ON events(date,time)")
        self.conn.execute("CREATE INDEX IF NOT EXISTS idx_events_series ON events(series_id)")
        self.conn.commit()
        self.settings = self.load_settings()
        self.selected = datetime.date.today()
        self.view_year, self.view_month = self.selected.year, self.selected.month
        self.tab = "calendar"
        self.filter_cat = "Все"
        self.search_text = ""
        self.root_box = BoxLayout(orientation="vertical", padding=dp(14), spacing=dp(10))
        with self.root_box.canvas.before:
            self.wallpaper_color = Color(1, 1, 1, 1)
            self.wallpaper_rect = Rectangle(pos=self.root_box.pos, size=self.root_box.size)
        self.root_box.bind(pos=self._update_wallpaper_rect, size=self._update_wallpaper_rect)
        self.apply_theme()
        if self.settings.get("intro_seen") != "true":
            self.render_intro()
        else:
            self.render()
        Clock.schedule_interval(self.check_reminders, 15)
        Clock.schedule_once(self.check_reminders, 1)
        Clock.schedule_once(self.request_android_permissions, 1)
        Clock.schedule_once(self.sync_android_alarms, 2)
        self._sounds = {}
        return self.root_box

    def request_android_permissions(self, *_):
        try:
            from android.permissions import request_permissions
            request_permissions(["android.permission.POST_NOTIFICATIONS"])
        except Exception:
            # На ПК или старых версиях Android runtime-разрешение не требуется.
            pass

    def request_exact_alarm_permission(self):
        try:
            from jnius import autoclass
            PythonActivity = autoclass("org.kivy.android.PythonActivity")
            Scheduler = autoclass("com.aura.auracalendar.ReminderScheduler")
            Scheduler.requestExactAlarmPermission(PythonActivity.mActivity)
        except Exception:
            self.message("Настройка точных будильников доступна только в Android 12 и новее.")

    def play_reminder_sound(self, sound_name):
        if self.settings.get("sound", "true") != "true" or sound_name == "none":
            return
        sound_name = sound_name if sound_name in ("chime", "bell", "soft") else "chime"
        sound = self._sounds.get(sound_name)
        if sound is None:
            sound_path = Path(__file__).parent / "assets" / (sound_name + ".wav")
            if sound_path.exists():
                sound = SoundLoader.load(str(sound_path))
                self._sounds[sound_name] = sound
        if sound:
            try:
                sound.stop(); sound.play()
            except Exception:
                pass

    def load_settings(self):
        rows = self.conn.execute("SELECT key,value FROM settings").fetchall()
        s = {r["key"]: r["value"] for r in rows}
        defaults = {"theme":"graphite","name":"","sound":"true","notify":"true",
                    "wallpaper":"none","avatar":""}
        defaults.update(s)
        return defaults

    def save_setting(self, key, value):
        self.settings[key] = str(value)
        self.conn.execute("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)",(key,str(value)))
        self.conn.commit()

    def palette(self):
        return THEMES.get(self.settings.get("theme","graphite"), THEMES["graphite"])

    def apply_theme(self):
        bg, surface, accent, fg = self.palette()
        Window.clearcolor = parse_color(bg)
        self.bg, self.surface, self.accent, self.fg = bg, surface, accent, fg

    def label(self, text, size=14, color=None, height=None, bold=False, halign="left"):
        w = Label(text=str(text), font_size=f"{size}sp", color=parse_color(color or self.fg),
                  size_hint_y=None if height else 1, height=dp(height) if height else None,
                  halign=halign, valign="middle", bold=bold)
        w.bind(size=lambda inst, val: setattr(inst, "text_size", (val[0], None)))
        return w

    def button(self, text, callback, bg=None, fg=None, height=44):
        b=AURAButton(text=text,bg=bg or self.surface,fg=fg or self.fg,height=dp(height))
        b.bind(on_release=lambda *_: callback())
        return b

    def section(self, text):
        return self.label(text, 17, self.accent, 34, True)

    def _update_wallpaper_rect(self, *_):
        if hasattr(self, "wallpaper_rect"):
            self.wallpaper_rect.pos = self.root_box.pos
            self.wallpaper_rect.size = self.root_box.size

    def _intro_panel(self, icon, title, subtitle):
        panel = BoxLayout(orientation="horizontal", size_hint_y=None, height=dp(58),
                          padding=(dp(13), dp(7)), spacing=dp(12))
        with panel.canvas.before:
            Color(*parse_color(self.surface)[:3], .92)
            panel._bg = RoundedRectangle(pos=panel.pos, size=panel.size, radius=[dp(14)])
        panel.bind(pos=lambda w, v: setattr(w._bg, "pos", v),
                   size=lambda w, v: setattr(w._bg, "size", v))
        glyph = Label(text=icon, font_size="21sp", color=parse_color(self.accent),
                      size_hint_x=None, width=dp(34))
        panel.add_widget(glyph)
        copy = BoxLayout(orientation="vertical", spacing=dp(1))
        copy.add_widget(self.label(title, 13, self.fg, 21, True))
        copy.add_widget(self.label(subtitle, 10, "#AAA6A0", 18))
        panel.add_widget(copy)
        return panel

    def render_intro(self):
        """Premium first-launch welcome screen; can also be reopened from Profile."""
        self.apply_theme()
        self.root_box.clear_widgets()
        self.root_box.padding = (dp(22), dp(16), dp(22), dp(14))
        self.root_box.spacing = dp(7)
        # Reuse the root background layer so the intro does not leave extra
        # canvas instructions behind when the user enters the calendar.
        self.wallpaper_rect.texture = None
        self.wallpaper_color.rgba = parse_color(self.bg)

        top = BoxLayout(size_hint_y=None, height=dp(30))
        top.add_widget(self.label("A U R A   /   PERSONAL TIME", 9, self.accent, 24, True))
        top.add_widget(self.label("EST. 2026", 9, "#77747A", 24, halign="right"))
        self.root_box.add_widget(top)
        self.root_box.add_widget(Widget(size_hint_y=None, height=dp(8)))

        mark = AuraMark(accent=self.accent, size_hint_y=None, height=dp(142))
        self.root_box.add_widget(mark)
        brand = BoxLayout(orientation="vertical", size_hint_y=None, height=dp(100), spacing=dp(1))
        brand.add_widget(self.label("AURA", 36, self.fg, 48, True, "center"))
        brand.add_widget(self.label("C A L E N D A R", 11, self.accent, 22, True, "center"))
        brand.add_widget(self.label("Твоё время. Твой ритм.", 14, "#B8B3AC", 25, False, "center"))
        self.root_box.add_widget(brand)

        intro_line = BoxLayout(size_hint_y=None, height=dp(36), padding=(dp(2), 0))
        intro_line.add_widget(self.label("ПРОСТРАНСТВО ДЛЯ ВАЖНОГО", 9, self.accent, 24, True))
        self.root_box.add_widget(intro_line)
        self.root_box.add_widget(self._intro_panel("◷", "Планируй красиво", "Месяц, дни и события — в одном месте"))
        self.root_box.add_widget(self._intro_panel("✦", "Не упускай важное", "Напоминания и повторяющиеся события"))
        self.root_box.add_widget(self._intro_panel("◈", "Настрой под себя", "Темы, обои и личный профиль"))
        self.root_box.add_widget(Widget())
        self.root_box.add_widget(self.button("НАЧАТЬ  →", self.finish_intro,
                                             self.accent, "#171411", 54))
        footer = BoxLayout(size_hint_y=None, height=dp(30))
        footer.add_widget(self.label("Меньше суеты. Больше жизни.", 10, "#85818A", 22, False, "center"))
        self.root_box.add_widget(footer)

    def finish_intro(self):
        self.save_setting("intro_seen", "true")
        self.root_box.padding = dp(14)
        self.root_box.spacing = dp(10)
        self.render()

    def render(self):
        self.apply_theme()
        wallpaper = self.settings.get("wallpaper", "none")
        if wallpaper not in ("", "none") and Path(wallpaper).exists():
            try:
                self.wallpaper_rect.texture = Image(source=wallpaper).texture
                self.wallpaper_color.rgba = (1, 1, 1, .22)
            except Exception:
                self.wallpaper_color.rgba = (1, 1, 1, 1)
        else:
            self.wallpaper_rect.texture = None
            self.wallpaper_color.rgba = (1, 1, 1, 1)
        self.root_box.clear_widgets()
        header=BoxLayout(size_hint_y=None,height=dp(48),spacing=dp(8))
        header.add_widget(self.label("AURA",22,self.accent, bold=True))
        greeting=("calendar · "+self.settings.get("name","").strip()) if self.settings.get("name","").strip() else "calendar"
        header.add_widget(self.label(greeting,14,self.fg))
        header.add_widget(self.label(datetime.date.today().strftime("%d.%m.%Y"),12,"#999999",halign="right"))
        self.root_box.add_widget(header)
        content=ScrollView()
        body=BoxLayout(orientation="vertical",spacing=dp(10),size_hint_y=None,padding=(0,0,0,dp(8)))
        body.bind(minimum_height=body.setter("height"))
        if self.tab=="calendar": self.render_calendar(body)
        elif self.tab=="events": self.render_events(body)
        else: self.render_profile(body)
        content.add_widget(body)
        self.root_box.add_widget(content)
        nav=GridLayout(cols=3,size_hint_y=None,height=dp(54),spacing=dp(6))
        for key,title in [("calendar","Календарь"),("events","События"),("profile","Профиль")]:
            nav.add_widget(self.button(("● " if self.tab==key else "")+title,
                                       lambda k=key:self.switch_tab(k),
                                       bg=self.accent if self.tab==key else self.surface,
                                       fg="#111111" if self.tab==key else self.fg,height=48))
        self.root_box.add_widget(nav)

    def switch_tab(self, tab):
        self.tab=tab; self.render()

    def get_events(self, date=None):
        if date:
            return self.conn.execute("SELECT * FROM events WHERE date=? ORDER BY time",(date.isoformat(),)).fetchall()
        return self.conn.execute("SELECT * FROM events ORDER BY date,time").fetchall()

    def render_calendar(self, body):
        upcoming=[r for r in self.get_events() if (r["date"]+" "+r["time"]) >= datetime.datetime.now().strftime("%Y-%m-%d %H:%M")]
        if upcoming:
            e=upcoming[0]
            box=BoxLayout(orientation="vertical",size_hint_y=None,height=dp(76),padding=dp(10),spacing=dp(3))
            box.add_widget(self.label("СЛЕДУЮЩЕЕ СОБЫТИЕ",10,self.accent,20,True))
            box.add_widget(self.label(f'{e["title"]}  ·  {e["date"]} {e["time"]}',15))
            body.add_widget(box)
        monthbar=BoxLayout(size_hint_y=None,height=dp(46),spacing=dp(8))
        monthbar.add_widget(self.button("‹",self.prev_month,height=40))
        monthbar.add_widget(self.label(f"{MONTHS[self.view_month-1]} {self.view_year}",18,self.accent,bold=True,halign="center"))
        monthbar.add_widget(self.button("›",self.next_month,height=40))
        body.add_widget(monthbar)
        grid=GridLayout(cols=7,spacing=dp(4),size_hint_y=None)
        grid.bind(minimum_height=grid.setter("height"))
        for day in WD: grid.add_widget(self.label(day,11,"#999999",28,halign="center"))
        cal=calendar.Calendar(firstweekday=0)
        for d in cal.itermonthdates(self.view_year,self.view_month):
            if d.month != self.view_month:
                txt=str(d.day); fg="#55555B"
            else:
                count=len(self.get_events(d))
                txt=str(d.day)+("\n•" if count else "")
                fg=self.accent if d==self.selected else self.fg
            b=AURAButton(text=txt,bg=self.accent if d==self.selected else self.surface,
                         fg="#111111" if d==self.selected else fg,height=dp(48))
            b.bind(on_release=lambda _,date=d:self.select_date(date))
            grid.add_widget(b)
        body.add_widget(grid)
        body.add_widget(self.section(self.selected.strftime("%d.%m.%Y") + " · События"))
        events=self.get_events(self.selected)
        if not events: body.add_widget(self.label("Пока пусто. Нажмите «+ Событие».",13,"#999999",44))
        for e in events: self.event_row(body,e)
        body.add_widget(self.button("+  Добавить событие",self.add_event,self.accent,"#111111",48))
        body.add_widget(self.section("Ближайшие 7 дней"))
        now_text=datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
        end=datetime.date.today()+datetime.timedelta(days=7)
        upcoming_week=[e for e in self.get_events()
                       if now_text <= e["date"]+" "+e["time"] < (end+datetime.timedelta(days=1)).isoformat()+" 00:00"]
        if not upcoming_week:
            body.add_widget(self.label("На ближайшие 7 дней событий нет",12,"#999999",32))
        for e in upcoming_week[:30]:
            d=datetime.date.fromisoformat(e["date"])
            body.add_widget(self.label(f'{d.strftime("%d.%m")}  {e["time"]}  ·  {e["title"]}',13,self.fg,34))

    def select_date(self,d):
        self.selected=d; self.view_year=d.year; self.view_month=d.month; self.render()
    def prev_month(self):
        self.view_month-=1
        if self.view_month<1:self.view_month=12;self.view_year-=1
        self.render()
    def next_month(self):
        self.view_month+=1
        if self.view_month>12:self.view_month=1;self.view_year+=1
        self.render()

    def event_row(self, body, e):
        row=BoxLayout(size_hint_y=None,height=dp(62),spacing=dp(6))
        row.add_widget(self.label(e["time"],13,self.accent,halign="center"))
        info=BoxLayout(orientation="vertical",spacing=dp(1))
        info.add_widget(self.label(e["title"],14,self.fg,25,True))
        sub=e["note"] or CATEGORIES.get(e["category"],CATEGORIES["other"])[0]
        if e["reminder"] >= 0:
            reminder_labels={0:"в момент события",10:"за 10 мин",60:"за час",1440:"за день"}
            sub += "  ·  "+reminder_labels.get(e["reminder"],"напоминание")
        if e["repeat_rule"]:
            sub += "  ·  повтор"
        info.add_widget(self.label(sub,10,"#999999",20))
        row.add_widget(info)
        row.add_widget(self.button("✎",lambda ev=dict(e):self.edit_event(ev),height=40))
        row.add_widget(self.button("×",lambda ev=dict(e):self.delete_event(ev),bg="#43272B",fg="#F0B8B8",height=40))
        body.add_widget(row)

    def add_event(self):
        self.event_form()

    def edit_event(self, event):
        self.event_form(event)

    def event_form(self, event=None):
        editing = event is not None
        box=BoxLayout(orientation="vertical",spacing=dp(7),padding=dp(10))
        title=TextInput(text=event["title"] if editing else "",hint_text="Название события",multiline=False,size_hint_y=None,height=dp(42))
        date=TextInput(text=event["date"] if editing else self.selected.isoformat(),hint_text="ГГГГ-ММ-ДД",multiline=False,size_hint_y=None,height=dp(42))
        time=TextInput(text=event["time"] if editing else "12:00",hint_text="ЧЧ:ММ",multiline=False,size_hint_y=None,height=dp(42))
        cat_names=[v[0] for v in CATEGORIES.values()]
        current_cat=CATEGORIES.get(event["category"],CATEGORIES["work"])[0] if editing else "Работа"
        category=Spinner(text=current_cat,values=cat_names,size_hint_y=None,height=dp(42))
        repeat_names=["Не повторять","Каждый день","По будням","Каждую неделю","Каждый месяц"]
        rule_to_name={"":"Не повторять","daily":"Каждый день","weekdays":"По будням","weekly":"Каждую неделю","monthly":"Каждый месяц"}
        repeat=Spinner(text=rule_to_name.get(event["repeat_rule"],"Не повторять") if editing else "Не повторять",values=repeat_names,size_hint_y=None,height=dp(42))
        sound_names=["Chime","Bell","Soft","Без звука"]
        snd_to_name={"chime":"Chime","bell":"Bell","soft":"Soft","none":"Без звука"}
        sound=Spinner(text=snd_to_name.get(event["sound"],"Chime") if editing else "Chime",values=sound_names,size_hint_y=None,height=dp(42))
        reminder_map={-1:"Нет",0:"В момент события",10:"За 10 минут",60:"За час",1440:"За день"}
        reminder=Spinner(text=reminder_map.get(event["reminder"],"Нет") if editing else "Нет",values=list(reminder_map.values()),size_hint_y=None,height=dp(42))
        note=TextInput(text=event["note"] if editing else "",hint_text="Заметка",size_hint_y=None,height=dp(62))
        for w in [title,date,time,category,repeat,sound,reminder,note]:box.add_widget(w)
        actions=BoxLayout(size_hint_y=None,height=dp(44),spacing=dp(7))
        pop=Popup(title="Редактировать событие" if editing else "Новое событие",content=box,size_hint=(.95,.94))
        actions.add_widget(self.button("Отмена",pop.dismiss))
        def save():
            if not title.text.strip():
                title.hint_text="Введите название"; return
            if len(title.text.strip()) > 120:
                self.message("Название должно быть не длиннее 120 символов."); return
            try:
                start=datetime.date.fromisoformat(date.text.strip())
                parsed_time=datetime.datetime.strptime(time.text.strip(), "%H:%M").time()
            except Exception:
                self.message("Проверьте дату (ГГГГ-ММ-ДД) и время (ЧЧ:ММ).")
                return
            catid=next((k for k,v in CATEGORIES.items() if v[0]==category.text),"work")
            rule={"Не повторять":"","Каждый день":"daily","По будням":"weekdays","Каждую неделю":"weekly","Каждый месяц":"monthly"}[repeat.text]
            snd={"Chime":"chime","Bell":"bell","Soft":"soft","Без звука":"none"}[sound.text]
            reminder_value={v:k for k,v in reminder_map.items()}[reminder.text]
            normalized_time=parsed_time.strftime("%H:%M")
            values=(start.isoformat(),normalized_time,title.text.strip(),note.text.strip(),catid,snd,"",rule,reminder_value)
            if editing:
                self.save_edited_event(event, values, pop, start)
                return
            series_id=uuid.uuid4().hex if rule else ""
            # Генерируем повторения на 12 месяцев вперёд; месячные даты
            # сохраняют исходное число (например, 31 января -> 28 февраля -> 31 марта).
            dates=build_repeat_dates(start,rule,365)
            try:
                with self.conn:
                    for day in dates:
                        self.conn.execute("""INSERT INTO events
                            (id,date,time,title,note,category,sound,image,repeat_rule,reminder,series_id,reminder_sent)
                            VALUES(?,?,?,?,?,?,?,?,?,?,?,0)""",
                            (uuid.uuid4().hex,day.isoformat(),normalized_time,title.text.strip(),note.text.strip(),catid,snd,"",rule,reminder_value,series_id))
            except sqlite3.Error as exc:
                self.message("Не удалось сохранить событие: "+str(exc)); return
            pop.dismiss(); self.selected=start; self.view_year=start.year; self.view_month=start.month
            self.sync_android_alarms(); self.render()
        actions.add_widget(self.button("Сохранить",save,self.accent,"#111111"))
        box.add_widget(actions); pop.open()

    def save_edited_event(self, event, values, form_popup, start):
        series_id=event["series_id"] if "series_id" in event.keys() else ""
        content=BoxLayout(orientation="vertical",spacing=dp(9),padding=dp(10))
        pop=Popup(title="Применить изменения",content=content,size_hint=(.88,.34))
        content.add_widget(self.label("Применить изменения только к этой дате или перестроить расписание?",13))
        row=BoxLayout(size_hint_y=None,height=dp(44),spacing=dp(7))
        row.add_widget(self.button("Отмена",pop.dismiss))
        def apply_all():
            try:
                with self.conn:
                    if series_id:
                        # Удаляем изменяемую часть серии, начиная с более ранней из
                        # старой и новой дат: перенос события назад не создаёт дубликаты.
                        cutoff=min(start.isoformat(), event["date"])
                        self.conn.execute("DELETE FROM events WHERE series_id=? AND date>=?",(series_id,cutoff))
                    else:
                        cutoff=event["date"]
                    new_series_id = (series_id or uuid.uuid4().hex) if values[7] else ""
                    future_dates=build_repeat_dates(start,values[7],365)
                    for index, occurrence_date in enumerate(future_dates):
                        occurrence_id=event["id"] if index==0 else uuid.uuid4().hex
                        self.conn.execute("""INSERT INTO events
                            (id,date,time,title,note,category,sound,image,repeat_rule,reminder,series_id,reminder_sent)
                            VALUES(?,?,?,?,?,?,?,?,?,?,?,0)""",
                            (occurrence_id,occurrence_date.isoformat(),values[1],values[2],values[3],values[4],values[5],values[6],values[7],values[8],new_series_id))
                pop.dismiss(); form_popup.dismiss(); self.selected=start; self.view_year=start.year; self.view_month=start.month; self.sync_android_alarms(); self.render()
            except (sqlite3.Error, ValueError) as exc:self.message("Не удалось изменить событие: "+str(exc))
        def apply_one():
            try:
                with self.conn:
                    self.conn.execute("""UPDATE events SET date=?,time=?,title=?,note=?,category=?,sound=?,image=?,repeat_rule=?,reminder=?,reminder_sent=0,android_scheduled=0 WHERE id=?""", values+(event["id"],))
                pop.dismiss(); form_popup.dismiss(); self.selected=start; self.view_year=start.year; self.view_month=start.month; self.sync_android_alarms(); self.render()
            except sqlite3.Error as exc:self.message("Не удалось изменить событие: "+str(exc))
        row.add_widget(self.button("Только это",apply_one))
        if series_id or values[7]: row.add_widget(self.button("Это и будущие",apply_all,self.accent,"#111111"))
        content.add_widget(row); pop.open()

    def delete_event(self, event):
        eid=event["id"] if isinstance(event, (dict, sqlite3.Row)) else event
        series_id=event.get("series_id","") if isinstance(event,dict) else (event["series_id"] if isinstance(event,sqlite3.Row) else "")
        content=BoxLayout(orientation="vertical",spacing=dp(10),padding=dp(10))
        pop=Popup(title="Удалить событие?",content=content,size_hint=(.9,.34))
        content.add_widget(self.label("Удалить только выбранную дату или всю серию повторов?",13))
        row=BoxLayout(size_hint_y=None,height=dp(44),spacing=dp(7))
        row.add_widget(self.button("Отмена",pop.dismiss))
        def yes_one():
            with self.conn:self.conn.execute("DELETE FROM events WHERE id=?",(eid,))
            pop.dismiss();self.sync_android_alarms();self.render()
        row.add_widget(self.button("Это",yes_one,bg="#6B3035"))
        if series_id:
            def yes_all():
                with self.conn:self.conn.execute("DELETE FROM events WHERE series_id=? AND date>=?",(series_id,event["date"]))
                pop.dismiss();self.sync_android_alarms();self.render()
            row.add_widget(self.button("Эта и будущие",yes_all,bg="#6B3035"))
        content.add_widget(row);pop.open()

    def render_events(self, body):
        search=TextInput(hint_text="Поиск по названию и заметке",text=self.search_text,multiline=False,size_hint_y=None,height=dp(44))
        cats=["Все"]+[v[0] for v in CATEGORIES.values()]
        sp=Spinner(text=self.filter_cat,values=cats,size_hint_y=None,height=dp(42))
        results=BoxLayout(orientation="vertical",spacing=dp(3),size_hint_y=None)
        results.bind(minimum_height=results.setter("height"))
        def refresh(*_):
            self.search_text=search.text
            self.filter_cat=sp.text
            results.clear_widgets()
            count=0
            q=self.search_text.casefold().strip()
            for e in self.get_events():
                if self.filter_cat!="Все" and CATEGORIES.get(e["category"],("",))[0]!=self.filter_cat: continue
                if q and q not in e["title"].casefold() and q not in e["note"].casefold(): continue
                self.event_row(results,e); count+=1
            if not count: results.add_widget(self.label("События не найдены",14,"#999999",50))
        search.bind(text=refresh)
        sp.bind(text=refresh)
        body.add_widget(search)
        body.add_widget(sp)
        body.add_widget(results)
        refresh()

    def render_profile(self, body):
        avatar=Path(__file__).parent/"assets"/"default_avatar.png"
        chosen=self.settings.get("avatar","")
        if chosen and Path(chosen).exists():avatar=Path(chosen)
        body.add_widget(self.section("Профиль"))
        img=Image(source=str(avatar),size_hint=(None,None),size=(dp(112),dp(112)))
        body.add_widget(img)
        body.add_widget(self.button("Выбрать аватар из галереи",lambda:self.choose_image("avatar")))
        name=TextInput(text=self.settings.get("name",""),hint_text="Ваше имя",multiline=False,size_hint_y=None,height=dp(44))
        body.add_widget(name)
        body.add_widget(self.button("Сохранить имя",lambda:(self.save_setting("name",name.text.strip()),self.render()),self.accent,"#111111"))
        total=self.conn.execute("SELECT COUNT(*) FROM events").fetchone()[0]
        body.add_widget(self.label(f"Всего событий: {total}",15,self.fg,36))
        body.add_widget(self.section("Оформление"))
        themes=GridLayout(cols=2,spacing=dp(6),size_hint_y=None)
        themes.bind(minimum_height=themes.setter("height"))
        for key in THEMES:
            themes.add_widget(self.button(key.capitalize(),lambda k=key:self.change_theme(k),
                                          THEMES[key][2],"#111111"))
        body.add_widget(themes)
        body.add_widget(self.section("Обои"))
        body.add_widget(self.button("Выбрать изображение для обоев",lambda:self.choose_image("wallpaper")))
        body.add_widget(self.button("Убрать обои",lambda:(self.save_setting("wallpaper","none"),self.render())))
        body.add_widget(self.section("Настройки"))
        body.add_widget(self.button("Посмотреть красивое интро", self.render_intro))
        body.add_widget(self.button("Звук: "+("Вкл" if self.settings["sound"]=="true" else "Выкл"),
                                    lambda:self.toggle("sound")))
        body.add_widget(self.button("Уведомления: "+("Вкл" if self.settings["notify"]=="true" else "Выкл"),
                                    lambda:self.toggle("notify")))
        body.add_widget(self.button("Разрешить точные напоминания Android", self.request_exact_alarm_permission))
        body.add_widget(self.label("Android: системные будильники и уведомления работают независимо от открытого приложения. Для точного времени на Android 12+ разрешите точные будильники; без него система может доставить уведомление с задержкой. На ПК используются напоминания внутри приложения.",10,"#999999",82))

    def choose_image(self, kind):
        # На Android используем системный выбор файла Plyer, на компьютере — встроенный проводник.
        try:
            from plyer import filechooser
            filechooser.open_file(on_selection=lambda selection:self._store_selected_image(kind,selection))
        except Exception:
            chooser=FileChooserListView(filters=["*.png","*.jpg","*.jpeg","*.webp"])
            box=BoxLayout(orientation="vertical",spacing=dp(8))
            box.add_widget(chooser)
            pop=Popup(title="Выберите изображение",content=box,size_hint=(.95,.9))
            row=BoxLayout(size_hint_y=None,height=dp(44),spacing=dp(8))
            row.add_widget(self.button("Отмена",pop.dismiss))
            def choose():
                if chooser.selection:
                    self._store_selected_image(kind,chooser.selection); pop.dismiss()
            row.add_widget(self.button("Выбрать",choose,self.accent,"#111111"))
            box.add_widget(row); pop.open()

    def _store_selected_image(self, kind, selection):
        if not selection: return
        try:
            import shutil
            source=Path(selection[0])
            if not source.exists(): return
            suffix=source.suffix.lower() or ".png"
            target=Path(self.user_data_dir)/(kind+suffix)
            shutil.copy2(source,target)
            self.save_setting(kind,str(target)); self.render()
        except Exception as exc:
            self.message("Не удалось сохранить изображение: "+str(exc))

    def sync_android_alarms(self, *_):
        """Rebuild native Android alarms from SQLite and retain delivered-state safely."""
        try:
            from jnius import autoclass
            PythonActivity = autoclass("org.kivy.android.PythonActivity")
            Scheduler = autoclass("com.aura.auracalendar.ReminderScheduler")
            context = PythonActivity.mActivity
            if self.settings.get("notify", "true") != "true":
                Scheduler.clearAll(context)
                with self.conn: self.conn.execute("UPDATE events SET android_scheduled=0")
                return
            rows = self.conn.execute(
                "SELECT * FROM events WHERE reminder>=0 AND reminder_sent=0 ORDER BY date,time"
            ).fetchall()
            pending = {str(event["id"]): bool(Scheduler.hasPending(context, str(event["id"])))
                       for event in rows}
            Scheduler.clearAll(context)
            now = datetime.datetime.now()
            with self.conn:
                self.conn.execute("UPDATE events SET android_scheduled=0")
                for event in rows:
                    try:
                        event_time = datetime.datetime.fromisoformat(event["date"] + " " + event["time"])
                        alert_time = event_time - datetime.timedelta(minutes=event["reminder"])
                        was_scheduled = bool(event["android_scheduled"])
                        has_pending = pending.get(str(event["id"]), False)
                        if event_time <= now:
                            self.conn.execute("UPDATE events SET reminder_sent=1 WHERE id=?", (event["id"],))
                            continue
                        # A missing persisted alarm after its due time means the receiver
                        # already fired it; don't show a duplicate when the app is reopened.
                        if was_scheduled and not has_pending and alert_time <= now:
                            self.conn.execute("UPDATE events SET reminder_sent=1 WHERE id=?", (event["id"],))
                            continue
                        fire_at = max(alert_time, now)
                        millis = int(fire_at.timestamp() * 1000)
                        Scheduler.schedule(context, str(event["id"]), millis,
                                           str(event["title"]), str(event["date"] + " · " + event["time"]))
                        self.conn.execute("UPDATE events SET android_scheduled=1 WHERE id=?", (event["id"],))
                    except Exception:
                        continue
        except Exception:
            # On desktop or before the Android Java classes are packaged, use
            # the in-app reminder checker instead.
            try:
                with self.conn:
                    self.conn.execute("UPDATE events SET android_scheduled=0")
            except Exception:
                pass

    def check_reminders(self, *_):
        if self.settings.get("notify","true")!="true": return
        now=datetime.datetime.now().replace(second=0,microsecond=0)
        # Окно в две минуты не теряет уведомление при небольшом опоздании
        # после возврата приложения из фона. Флаг хранится в SQLite.
        rows=self.conn.execute("SELECT * FROM events WHERE reminder>=0 AND reminder_sent=0 AND android_scheduled=0").fetchall()
        for e in rows:
            try: event_time=datetime.datetime.fromisoformat(e["date"]+" "+e["time"])
            except Exception: continue
            alert_time=event_time-datetime.timedelta(minutes=e["reminder"])
            if alert_time <= now <= event_time:
                # Если приложение было ненадолго свёрнуто, напоминание доставляется
                # при возвращении, пока само событие ещё не прошло.
                with self.conn:
                    changed=self.conn.execute("UPDATE events SET reminder_sent=1 WHERE id=? AND reminder_sent=0",(e["id"],)).rowcount
                if not changed: continue
                self.play_reminder_sound(e["sound"])
                try:
                    from plyer import notification
                    notification.notify(title="AURAcalendar · напоминание",message=e["title"],timeout=10)
                except Exception:
                    self.message("Напоминание: "+e["title"])
            elif now > event_time:
                # Не показываем устаревшие напоминания о событиях, которые уже прошли.
                with self.conn:
                    self.conn.execute("UPDATE events SET reminder_sent=1 WHERE id=? AND reminder_sent=0",(e["id"],))

    def change_theme(self,key):
        self.save_setting("theme",key);self.render()
    def toggle(self,key):
        self.save_setting(key,"false" if self.settings[key]=="true" else "true")
        if key == "notify": self.sync_android_alarms()
        self.render()

    def message(self, text):
        Popup(title="AURAcalendar",content=Label(text=text),size_hint=(.9,.35)).open()

    def on_pause(self):
        return True
    def on_resume(self):
        # Проверяем пропущенное уведомление сразу после возвращения в приложение.
        Clock.schedule_once(self.check_reminders, .5)
        Clock.schedule_once(self.sync_android_alarms, 1)
    def on_stop(self):
        self.conn.close()

if __name__ == "__main__":
    AURAApp().run()
