import telebot
from telebot import types
import sqlite3

TOKEN = ""
bot = telebot.TeleBot(TOKEN)

ADMIN_IDS = []
CHANNEL_ID =
ADMIN_PASSWORD = ""
DB = 'db.db'

def init_users_db():
    conn = sqlite3.connect('users.db')
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY,
            ref INTEGER,
            stars REAL DEFAULT 0,
            invited INTEGER DEFAULT 0
        )
    """)
    conn.commit()
    conn.close()

init_users_db()

def sqlite_get_user(user_id):
    row = sqlite3.connect('users.db').cursor().execute(
        "SELECT id, ref, stars, invited FROM users WHERE id=?", (user_id,)
    ).fetchone()
    if row:
        return {'id':row[0],'ref':row[1],'stars':row[2],'invited':row[3]}
    return None

def sqlite_add_user(user_id, ref=None):
    conn = sqlite3.connect(DB, timeout=10)
    conn.execute(
        "INSERT OR IGNORE INTO users(id, ref) VALUES(?,?)",
        (user_id, ref)
    )
    conn.commit()
    conn.close()

def sqlite_update_user(user_id, **fields):
    cols = ", ".join(f"{k}=?" for k in fields)
    args = list(fields.values()) + [user_id]
    conn = sqlite3.connect(DB, timeout=10)
    conn.execute(f"UPDATE users SET {cols} WHERE id=?", args)
    conn.commit()
    conn.close()

def init_db():
    conn = sqlite3.connect(DB)
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY,
            ref INTEGER,
            stars REAL DEFAULT 0,
            invited INTEGER DEFAULT 0
        )""")
    c.execute("CREATE TABLE IF NOT EXISTS sponsors (channel TEXT PRIMARY KEY)")
    try:
        c.execute("ALTER TABLE users ADD COLUMN rewarded INTEGER DEFAULT 0")
    except sqlite3.OperationalError:
        pass
    c.execute("""
        CREATE TABLE IF NOT EXISTS promo_codes (
            code TEXT PRIMARY KEY,
            reward REAL,
            uses_left INTEGER
        )""")
    c.execute("""
        CREATE TABLE IF NOT EXISTS used_promo (
            user_id INTEGER,
            code TEXT,
            PRIMARY KEY(user_id, code)
        )""")
    c.execute("""
        CREATE TABLE IF NOT EXISTS withdrawals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            amount REAL,
            status TEXT,
            created_at TEXT
        )""")
    c.execute("""
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value REAL
        )""")
    c.execute("INSERT OR IGNORE INTO settings(key, value) VALUES('referral_reward', 5)")
    c.execute("INSERT OR IGNORE INTO settings(key, value) VALUES('btn_theme', 0)")
    conn.commit()
    conn.close()

init_db()

def ensure_total_earned_column():
    cols = [row[1] for row in db_query("PRAGMA table_info(users)")]
    if 'total_earned' not in cols:
        db_execute("ALTER TABLE users ADD COLUMN total_earned REAL DEFAULT 0")

def db_query(sql, args=(), one=False):
    conn = sqlite3.connect(DB, timeout=10)
    cur = conn.cursor()
    cur.execute(sql, args)
    rv = cur.fetchall()
    conn.commit()
    conn.close()
    return (rv[0] if rv else None) if one else rv

def db_execute(sql, args=()):
    conn = sqlite3.connect(DB, timeout=10)
    cur = conn.cursor()
    cur.execute(sql, args)
    conn.commit()
    conn.close()

db_execute("""
CREATE TABLE IF NOT EXISTS pending_requests(
    user_id INTEGER,
    chat_id INTEGER,
    chat_username TEXT,
    PRIMARY KEY(user_id, chat_id)
)
""")

def ensure_sub_reward_column():
    cols = [row[1] for row in db_query("PRAGMA table_info(users)")]
    if 'sub_reward' not in cols:
        db_execute("ALTER TABLE users ADD COLUMN sub_reward INTEGER DEFAULT 0")


def get_main_menu():
    mk = types.ReplyKeyboardMarkup(resize_keyboard=True)
    mk.add("Профиль✨", "Лидеры🏆")
    mk.add("Промокоды🎁", "Вывод💸" )
    return mk

def get_withdraw_menu():
    mk = types.ReplyKeyboardMarkup(resize_keyboard=True)
    mk.add("15⭐", "25⭐", "50⭐")
    mk.add("Назад")
    return mk
def get_admin_menu():
    mk = types.ReplyKeyboardMarkup(resize_keyboard=True)
    mk.add("Изменить награду за реферала", "Сообщение всем")
    mk.add("Добавить промокод", "Добавить спонсора")
    mk.add("Список спонсоров", "Удалить спонсора")
    mk.add("⬅️ Назад")
    return mk
from telebot.apihelper import ApiTelegramException


def check_user_subscriptions(user_id):
    rows = db_query("SELECT channel FROM sponsors")
    missing = []

    for (ch,) in rows:
        if ch.startswith('@') and ch.lower().endswith('bot'):
            continue

        chat_id = None
        chat_username = None

        if ' ' in ch:
            parts = ch.split()
            try:
                chat_id = int(parts[1])
            except ValueError:
                pass
            link = parts[0]
        else:
            link = ch
            if ch.startswith('@'):
                chat_username = ch.lstrip('@')
            elif ch.startswith('http'):
                chat_username = ch.rstrip('/').split('/')[-1]

        try:
            target = chat_id if chat_id is not None else f"@{chat_username}"
            member = bot.get_chat_member(target, user_id)

            if member.status in ("member", "administrator", "creator"):
                continue

        except ApiTelegramException:
            pass

        pending = None

        if chat_id is not None:
            pending = db_query(
                "SELECT 1 FROM pending_requests WHERE user_id = ? AND chat_id = ?",
                (user_id, chat_id),
                one=True
            )

        if not pending and chat_username:
            pending = db_query(
                "SELECT 1 FROM pending_requests WHERE user_id = ? AND chat_username = ?",
                (user_id, chat_username),
                one=True
            )

        if pending:
            continue

        missing.append(link)

    return missing

def get_sponsor_keyboard(user_id):
    rows    = db_query("SELECT channel FROM sponsors")
    missing = check_user_subscriptions(user_id)

    kb = types.InlineKeyboardMarkup()
    for (ch,) in rows:
        parts = ch.split()
        link  = parts[0]

        if link.startswith("http://") or link.startswith("https://"):
            kb.add(types.InlineKeyboardButton(
                text="🚀 Перейти",
                url=link
            ))
            continue

        if link.startswith('@') and not link.lower().endswith('bot'):
            if link in missing:
                kb.add(types.InlineKeyboardButton(
                    text=f"🔗 Подписаться",
                    url=f"https://t.me/{link.lstrip('@')}"
                ))
            continue

        if link.startswith('@') and link.lower().endswith('bot'):
            kb.add(types.InlineKeyboardButton(
                text=f"👻 Нажать /start",
                url=f"https://t.me/{link.lstrip('@')}"
            ))
            continue

    kb.add(types.InlineKeyboardButton("✅ Я подписался", callback_data="check_subs"))
    return kb


def check_subscription(message):
    user_id = message.from_user.id
    missing = check_user_subscriptions(user_id)
    if missing:
        bot.send_message(
            user_id,
            "🚫 Чтобы пользоваться ботом, подпишитесь на все каналы ниже:",
            reply_markup=get_sponsor_keyboard(user_id)
        )
        return False
    return True
@bot.message_handler(commands=['start'])
def start(message):
    user_id = message.from_user.id
    parts = message.text.split()
    ref = int(parts[1]) if len(parts)>1 and parts[1].isdigit() else None
    existed = db_query("SELECT 1 FROM users WHERE id = ?", (user_id,), one=True)
    if not existed:
        db_execute(
            "INSERT INTO users(id, ref, stars, invited, sub_reward) VALUES(?, ?, 0, 0, 0)",
            (user_id, ref)
        )
        if ref and ref != user_id:
            try:
                newcomer = bot.get_chat(user_id)
                newcomer_name = f"@{newcomer.username}" if newcomer.username else f"ID {user_id}"
                bot.send_message(
                    ref,
                    f"👤 По вашей реферальной ссылке перешёл: {newcomer_name}\n"
                    f"⭐ Награда начислится после того, как он подпишется на все каналы."
                )
            except ApiTelegramException:
                pass
    missing = check_user_subscriptions(user_id)
    if missing:
        bot.send_message(
            user_id,
            "🚫 Чтобы пользоваться ботом, подпишитесь на все каналы ниже:",
            reply_markup=get_sponsor_keyboard(user_id)
        )
        return
    else:
        bot.send_message(user_id, "🎉 Добро пожаловать!", reply_markup=get_main_menu())

@bot.chat_join_request_handler()
def handle_chat_join_request(request):
    requester_id = request.from_user.id
    chat_id = request.chat.id
    chat_username = getattr(request.chat, "username", None)
    db_execute(
        "INSERT OR REPLACE INTO pending_requests(user_id, chat_id, chat_username) VALUES (?, ?, ?)",
        (requester_id, chat_id, chat_username)
    )

@bot.callback_query_handler(func=lambda c: c.data == "check_subs")
def on_check_subs(c):
    user_id = c.from_user.id
    missing = check_user_subscriptions(user_id)

    if missing:
        bot.edit_message_text(
            "❌ Вы ещё не подписались на все каналы. Пожалуйста, подписывайтесь на следующие каналы:",
            chat_id=c.message.chat.id,
            message_id=c.message.message_id,
            reply_markup=get_sponsor_keyboard(user_id)
        )
    else:
        row = db_query("SELECT sub_reward, ref FROM users WHERE id = ?", (user_id,), one=True)
        sub_flag = row[0] if row else 0
        referrer = row[1] if row and len(row) > 1 else None

        try:
            referral_reward_row = db_query("SELECT value FROM settings WHERE key='referral_reward'", one=True)
            referral_reward = int(referral_reward_row[0]) if referral_reward_row else 0
        except (TypeError, ValueError, IndexError):
            referral_reward = 0

        if not sub_flag:
            db_execute(
                "UPDATE users SET sub_reward = 1 WHERE id = ?",
                (user_id,)
            )
            if referrer and referrer != user_id and referral_reward > 0:
                db_execute(
                    "UPDATE users SET stars = stars + ?, total_earned = total_earned + ?, invited = invited + 1 WHERE id = ?",
                    (referral_reward, referral_reward, referrer))
        bot.edit_message_text(
            "✅ Спасибо за подписку! Теперь вы можете пользоваться ботом.",
            chat_id=c.message.chat.id,
            message_id=c.message.message_id
        )
        bot.send_message(user_id, "🎉 Добро пожаловать! Прочитайте правила - https://t.me/+9PRwf-IZGQFjOWJi", reply_markup=get_main_menu())

@bot.callback_query_handler(func=lambda c: c.data == "back_to_start")
def back_to_start(c):
    user_id = c.from_user.id
    bot.send_message(user_id, "Вы можете начать с начала: нажмите /start для повторного запроса подписок.")

@bot.message_handler(func=lambda m: m.text == 'Профиль✨')
def show_profile(m):
    if not check_subscription(m):
        return
    data = db_query("SELECT stars, invited, total_earned FROM users WHERE id=?", (m.from_user.id,), one=True)
    if data:
        stars, inv, total = data
        total = total or 0
        link = f"https://t.me/{bot.get_me().username}?start={m.from_user.id}"
        cap = (
            f"⭐ Баланс: {stars:.1f}\n"
            f"📊 Всего заработано: {total:.1f} ⭐\n"
            f"👥 Приглашено: {inv}\n"
            f"🔗 Ваша ссылка: {link}"
        )
        bot.send_message(m.chat.id, cap)
def get_balance(user_id):
    row = db_query("SELECT stars FROM users WHERE id = ?", (user_id,), one=True)
    return row[0] if row else 0

def update_balance(user_id, delta):
    db_execute(
        "UPDATE users SET stars=stars+?, total_earned=total_earned+? WHERE id=?",
        (delta, delta, user_id)
    )
@bot.message_handler(func=lambda m: m.text == 'Промокоды🎁')
def ask_promo(m):
    if not check_subscription(m):
        return
    msg = bot.send_message(m.chat.id, 'Введите промокод💌:')
    bot.register_next_step_handler(msg, check_promo)

def check_promo(m):
    try:
        if not m.text:
            msg = bot.send_message(m.chat.id, 'Пожалуйста, введите промокод')
            bot.register_next_step_handler(msg, check_promo)
            return

        code = m.text.strip().upper()
        promo = db_query("SELECT reward,uses_left FROM promo_codes WHERE code=?", (code,), one=True)
        used = db_query("SELECT 1 FROM used_promo WHERE user_id=? AND code=?", (m.from_user.id, code), one=True)
        if promo and promo[1] > 0 and not used:
            rew = promo[0]
            db_execute("UPDATE promo_codes SET uses_left=uses_left-1 WHERE code=?", (code,))
            db_execute("INSERT INTO used_promo(user_id,code) VALUES(?,?)", (m.from_user.id, code))
            db_execute("UPDATE users SET stars=stars+?, total_earned=total_earned+? WHERE id=?", (rew, rew, m.from_user.id))
            bot.send_message(m.chat.id, f"Промокод принят! +{rew} ⭐")
        else:
            bot.send_message(m.chat.id, 'Неверный или исчерпан😥')
    except sqlite3.DatabaseError:
        bot.send_message(m.chat.id, 'Ошибка базы данных при проверке промокода.')
    except ApiTelegramException:
        bot.send_message(m.chat.id, 'Ошибка отправки сообщения.')

@bot.message_handler(func=lambda m: m.text == 'Вывод💸')
def withdraw_command(message):
    user_id = message.from_user.id
    ref_count = db_query("SELECT invited FROM users WHERE id = ?", (user_id,), one=True)
    ref_count = ref_count[0] if ref_count else 0
    if ref_count < 5:
        bot.send_message(
            user_id,
            f"❌Для вывода нужно пригласить минимум 5 человек. Сейчас у вас: {ref_count}",
            reply_markup=get_main_menu()
        )
        return
    data = db_query("SELECT stars FROM users WHERE id = ?", (user_id,), one=True)
    if not data:
        bot.send_message(user_id, "❌ Вы не зарегистрированы.", reply_markup=get_main_menu())
        return
    balance = data[0]
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    for amt in (15, 25, 50):
        if balance >= amt:
            markup.add(f"{amt} ⭐")
    markup.add("⬅️ Назад")
    bot.send_message(
        user_id,
        f" 💸Ваш баланс: {balance:.1f} ⭐\nВыберите сумму для вывода:",
        reply_markup=markup
    )

@bot.message_handler(func=lambda m: m.text is not None and any(m.text.startswith(str(amt)) for amt in [15, 25, 50]) and "⭐" in m.text)
def withdraw_amount(message):
    user_id = message.from_user.id
    amount = int(''.join(filter(str.isdigit, message.text)))
    data = db_query("SELECT stars FROM users WHERE id = ?", (user_id,), one=True)
    balance = data[0]
    if balance < amount:
        bot.send_message(user_id, "❗ Недостаточно звёзд для вывода.", reply_markup=get_main_menu())
        return
    pending = db_query(
        "SELECT id FROM withdrawals WHERE user_id = ? AND status = 'pending'",
        (user_id,),
        one=True
    )
    if pending:
        bot.send_message(user_id, "⏳У вас уже есть заявка на вывод.", reply_markup=get_main_menu())
        return
    new_balance = balance - amount
    db_execute("UPDATE users SET stars = ? WHERE id = ?", (new_balance, user_id))
    db_execute(
        "INSERT INTO withdrawals(user_id,amount,status,created_at) VALUES(?,?,? , datetime('now'))",
        (user_id, amount, 'pending')
    )
    invited = db_query("SELECT id FROM users WHERE ref = ?", (user_id,))
    invited_lines = []
    for (inv_id,) in invited:
        try:
            inv_chat = bot.get_chat(inv_id)
            inv_name = f"@{inv_chat.username}" if inv_chat.username else f"ID {inv_id}"
        except ApiTelegramException:
            inv_name = f"ID {inv_id}"
        invited_lines.append(f"- {inv_name}")
    invited_list = "\n".join(invited_lines) or "Нет приглашённых"
    username = message.from_user.username
    user_repr = f"@{username}" if username else f"ID {user_id}"
    text = (
        f"💸 Новая заявка на вывод:\n\n"
        f"👤 Пользователь: {user_repr}\n"
        f"💰 Баланс после списания: {new_balance:.1f} ⭐\n"
        f"💸 Сумма вывода: {amount} ⭐\n"
        f"👥 Приглашённые:\n{invited_list}"
    )
    kb = types.InlineKeyboardMarkup()
    kb.add(
        types.InlineKeyboardButton("✅ Одобрить", callback_data=f"approve_withdraw_{user_id}"),
        types.InlineKeyboardButton("❌ Отклонить", callback_data=f"reject_withdraw_{user_id}")
    )
    bot.send_message(CHANNEL_ID, text, reply_markup=kb)
    bot.send_message(user_id, "✅ Ваша заявка отправлена на проверку. Она будет рассмотрена в течении 72 часов", reply_markup=get_main_menu())

@bot.callback_query_handler(func=lambda c: c.data.startswith(("approve_withdraw_","reject_withdraw_")))
def process_withdraw_callback(c):
    action, user_id_str = c.data.split("_",2)[1:]
    user_id = int(user_id_str)
    row = db_query(
        "SELECT id, amount FROM withdrawals WHERE user_id = ? AND status = 'pending'",
        (user_id,),
        one=True
    )
    if not row:
        bot.answer_callback_query(c.id, "❌ Заявка не найдена.")
        return
    wid, amount = row
    if c.data.startswith("approve_withdraw_"):
        db_execute("UPDATE withdrawals SET status = 'approved' WHERE id = ?", (wid,))
        kb2 = types.InlineKeyboardMarkup()
        kb2.add(types.InlineKeyboardButton(
            "🎁 Подарок отправлен", callback_data=f"gift_sent_{wid}"
        ))
        bot.edit_message_reply_markup(CHANNEL_ID, c.message.message_id, reply_markup=kb2)
        bot.send_message(user_id, f"✅ Ваша заявка на вывод {amount} ⭐ одобрена!")
    else:
        db_execute("UPDATE withdrawals SET status = 'rejected' WHERE id = ?", (wid,))
        bot.edit_message_reply_markup(CHANNEL_ID, c.message.message_id, reply_markup=None)
        bot.send_message(user_id, f"❌ Ваша заявка на вывод {amount} ⭐ отклонена. Звёзды не возвращаются.")
    bot.answer_callback_query(c.id)

@bot.callback_query_handler(func=lambda c: c.data.startswith("gift_sent_"))
def gift_sent_callback(c):
    wid = int(c.data.split("_",2)[2])
    db_execute("UPDATE withdrawals SET status = 'gifted' WHERE id = ?", (wid,))
    bot.edit_message_reply_markup(CHANNEL_ID, c.message.message_id, reply_markup=None)
    bot.answer_callback_query(c.id, "Статус обновлён")

@bot.message_handler(func=lambda m: m.text == '⬅️ Назад')
def back_from_withdraw(m):
    bot.send_message(
        m.chat.id,
        "🔙 Вы вернулись в главное меню.",
        reply_markup=get_main_menu()
    )

@bot.message_handler(func=lambda m: m.text == 'Лидеры🏆')
def send_top10(m):
    if not check_subscription(m):
        return
    rows = db_query("SELECT id, invited FROM users ORDER BY invited DESC LIMIT 10")
    if not rows:
        bot.send_message(m.chat.id, "Пока нет данных.", reply_markup=get_main_menu())
        return

    text = ["🏆Топ‑10 за всё время:"]
    for i, (uid, cnt) in enumerate(rows, start=1):
        try:
            user = bot.get_chat(uid)
            name = f"{user.username}" if user.username else str(uid)
        except telebot.apihelper.ApiTelegramException:
            name = str(uid)
        text.append(f"{i}. {name} — {cnt} приглашений")

    bot.send_message(m.chat.id, "\n".join(text), reply_markup=get_main_menu())

admin_states = {}
broadcast_sessions = {}

@bot.message_handler(commands=['s'])
def enter_admin(m):
    if m.from_user.id in ADMIN_IDS:
        msg = bot.send_message(m.chat.id, 'пароль')
        bot.register_next_step_handler(msg, check_admin)
    else:
        bot.send_message(m.chat.id, '⛔Нет доступа')

def check_admin(m):
    if m.text == ADMIN_PASSWORD:
        admin_states[m.from_user.id] = True
        bot.send_message(m.chat.id, 'В админ-панели', reply_markup=get_admin_menu())
    else:
        bot.send_message(m.chat.id, '❌')

def ask_user_to_subscribe_again(user_id):
    missing = check_user_subscriptions(user_id)
    if missing:
        bot.send_message(
            user_id,
            "🚫 Чтобы пользоваться ботом, подпишитесь на все каналы ниже:",
            reply_markup=get_sponsor_keyboard(missing)
        )
    else:
        bot.send_message(user_id, "✅ Все каналы проверены, можете пользоваться ботом.")
def save_sponsor(m):
    if m.text.startswith('@') or m.text.startswith('https://t.me/'):
        if 'bot' in m.text.lower():
            db_execute("INSERT INTO sponsors(channel) VALUES(?)", (m.text,))
            bot.send_message(m.chat.id, '✅ Спонсор-бот добавлен', reply_markup=get_admin_menu())
        else:
            db_execute("INSERT INTO sponsors(channel) VALUES(?)", (m.text,))
            bot.send_message(m.chat.id, '✅ Спонсор добавлен', reply_markup=get_admin_menu())

        ask_user_to_subscribe_again(m.chat.id)
    else:
        bot.send_message(m.chat.id, 'Неверный формат', reply_markup=get_admin_menu())

def delete_sponsor(m):
    if m.text == '⬅️ Назад':
        bot.send_message(m.chat.id, 'В админ-панель', reply_markup=get_admin_menu())
    else:
        db_execute("DELETE FROM sponsors WHERE channel=?", (m.text,))
        bot.send_message(m.chat.id, '✅ Спонсор удалён', reply_markup=get_admin_menu())

@bot.message_handler(func=lambda m: admin_states.get(m.from_user.id))
def admin_router(m):
    text = m.text
    if text == 'Изменить награду за реферала':
        msg = bot.send_message(m.chat.id, 'Введите новую награду:')
        bot.register_next_step_handler(msg, set_ref_reward)
    elif text == 'Сообщение всем':
        msg = bot.send_message(
            m.chat.id,
            '📨 Перешлите (форвардом) или отправьте заново то сообщение, которое нужно разослать ВСЕМ.\n'
            'После этого бот спросит про кнопку (URL|Текст кнопки). Если кнопки не нужно, просто ответьте «Нет» или оставьте пустым.'
        )
        bot.register_next_step_handler(msg, ask_to_forward_message)
    elif text == 'Добавить промокод':
        msg = bot.send_message(m.chat.id, 'Введите код, награду и лимит через пробел:')
        bot.register_next_step_handler(msg, save_promo_admin)

    elif text == 'Добавить спонсора':
        msg = bot.send_message(m.chat.id, 'Введите @channel:')
        bot.register_next_step_handler(msg, save_sponsor)
    elif text == 'Список спонсоров':
        sp = db_query('SELECT channel FROM sponsors')
        bot.send_message(m.chat.id, '\n'.join([s[0] for s in sp]) or 'Нет')
    elif text == 'Удалить спонсора':
        sp = db_query('SELECT channel FROM sponsors')
        mk = types.ReplyKeyboardMarkup(resize_keyboard=True)
        for s in sp:
            mk.add(s[0])
        mk.add('⬅️ Назад')
        msg = bot.send_message(m.chat.id, 'Выберите канал:', reply_markup=mk)
        bot.register_next_step_handler(msg, delete_sponsor)
    elif text == '⬅️ Назад':
        bot.send_message(m.chat.id, 'Главное меню', reply_markup=get_main_menu())
        admin_states[m.from_user.id] = False

def set_ref_reward(m):
    try:
        val = float(m.text)
        db_execute("UPDATE settings SET value=? WHERE key='referral_reward'", (val,))
        bot.send_message(m.chat.id, '✅ Изменено')
    except ValueError:
        bot.send_message(m.chat.id, 'Ошибка')
    bot.send_message(m.chat.id, 'В админ-панель', reply_markup=get_admin_menu())
def ask_to_forward_message(message):
    admin_id = message.from_user.id
    broadcast_sessions[admin_id] = {
        'chat_id': message.chat.id,
        'message_id': message.message_id
    }
    msg = bot.send_message(
        admin_id,
        'Теперь, если нужно прикрепить кнопку, введите в формате:\n'
        'URL|Текст кнопки\n'
        'Если кнопки не нужно, просто отправьте «Нет» или оставьте пустое сообщение.'
    )
    bot.register_next_step_handler(msg, do_broadcast_copy)
def do_broadcast_copy(message):
    admin_id = message.from_user.id
    session = broadcast_sessions.get(admin_id)
    if not session:
        bot.send_message(admin_id, "❗ Сессия потеряна. Повторите команду «Сообщение всем».")
        return
    text = message.text or ""
    btn_url = ""
    btn_text = ""
    if text.strip().lower() != 'нет' and text.strip():
        if '|' not in text:
            bot.send_message(admin_id, "❗ Неверный формат кнопки. Операция отменена.")
            broadcast_sessions.pop(admin_id, None)
            return
        parts = text.split('|', 1)
        btn_url = parts[0].strip()
        btn_text = parts[1].strip() if len(parts) > 1 else ""
        if not btn_url.startswith(('http://', 'https://', 'tg://', 'https://t.me/')):
            bot.send_message(admin_id, "❗ Неверный URL в кнопке. Операция отменена.")
            broadcast_sessions.pop(admin_id, None)
            return
        if not btn_text:
            bot.send_message(admin_id, "❗ Пустой текст кнопки. Операция отменена.")
            broadcast_sessions.pop(admin_id, None)
            return

    markup = None
    if btn_url and btn_text:
        markup = types.InlineKeyboardMarkup()
        markup.add(types.InlineKeyboardButton(btn_text, url=btn_url))

    orig_chat = session['chat_id']
    orig_msg_id = session['message_id']

    users = db_query('SELECT id FROM users')
    sent = 0
    for (user_id,) in users:
        try:
            bot.copy_message(
                chat_id=user_id,
                from_chat_id=orig_chat,
                message_id=orig_msg_id,
                reply_markup=markup
            )
            sent += 1
        except ApiTelegramException:
            continue

    bot.send_message(admin_id, f"✅ Рассылка выполнена. Отправлено примерно: {sent} пользователям.")
    bot.send_message(admin_id, "В админ-панель", reply_markup=get_admin_menu())
    broadcast_sessions.pop(admin_id, None)
def save_promo_admin(m):
    try:
        code, rew, lim = m.text.split()
        db_execute('INSERT OR REPLACE INTO promo_codes(code,reward,uses_left) VALUES(?,?,?)',
                   (code.upper(), float(rew), int(lim)))
        bot.send_message(m.chat.id, '✅ Промокод добавлен')
    except ValueError:
        bot.send_message(m.chat.id, 'Ошибка формата. Введите: КОД НАГРАДА ЛИМИТ')
    bot.send_message(m.chat.id, 'В админ-панель', reply_markup=get_admin_menu())
ensure_sub_reward_column()
ensure_total_earned_column()

bot.infinity_polling(timeout=10, long_polling_timeout=5)
