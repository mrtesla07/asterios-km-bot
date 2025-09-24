import asyncio
import logging
import os
import random
from dataclasses import dataclass, field
from datetime import datetime, timedelta, time as dtime
from typing import List, Optional, Tuple

import feedparser
from zoneinfo import ZoneInfo
from telegram import Update
from telegram.constants import ParseMode
from telegram.error import RetryAfter
from telegram.ext import Application, CommandHandler, ContextTypes, MessageHandler, filters

# ====== SECURITY: token only from environment ======
TOKEN = os.environ["TELEGRAM_TOKEN"]  # do not provide default

# ====== TIMEZONE: Europe/Moscow ======
TZ = ZoneInfo("Europe/Moscow")

# ====== RSS ======
FEED_URLS = {
    "boss": "https://asterios.tm/index.php?cmd=rss&serv=0&filter=epic&count=100&out=xml",
    "siege": "https://asterios.tm/index.php?cmd=rss&serv=0&filter=siege&out=xml",
    "tw": "https://asterios.tm/index.php?cmd=rss&serv=0&filter=tw&out=xml",
}

DAY_NAMES = ["(вс)", "(пн)", "(вт)", "(ср)", "(чт)", "(пт)", "(сб)"]
DATE_FMT = "%d.%m.%Y"

# ====== CHATS (consider moving to env for different deployments) ======
CHAT_GROUP = -1002162821222
CHAT_GROUP_GAREG = -1002215788892
CHAT_GROUP_EQUIPP = -1002103477991
CHAT_GROUP_PLKA = -1001606164544
CHAT_GROUP_MARIO1 = -1001733456948
CHAT_GROUP_MARIO2 = -1001689595930
CHAT_GROUP_MARADER = -1001346605280
CHAT_GROUP_ELLESAR = -1001546582023
CHAT_GROUP_PIYPIY = -1001903249049
PAPIS_DETI_GROUP = -1002132804742

INFO_GROUPS = [
    CHAT_GROUP,
    CHAT_GROUP_EQUIPP,
    CHAT_GROUP_GAREG,
    CHAT_GROUP_PLKA,
    CHAT_GROUP_MARIO1,
    CHAT_GROUP_MARIO2,
    CHAT_GROUP_MARADER,
    CHAT_GROUP_ELLESAR,
    CHAT_GROUP_PIYPIY,
]

REMINDER_GROUPS = [
    CHAT_GROUP_EQUIPP,
    CHAT_GROUP_GAREG,
    CHAT_GROUP_PLKA,
    CHAT_GROUP_MARIO1,
    CHAT_GROUP_MARIO2,
    CHAT_GROUP_MARADER,
    CHAT_GROUP_ELLESAR,
    CHAT_GROUP_PIYPIY,
]

JOKES = [
    "Как ты чертила? Из всех натуральных соков можешь позволить себе только желудочный?",
    "Что скучно, да? Харе дрочить, пора работать!!!",
    "Не умеешь работать мышкой — работай лопатой...",
    "Вступайте в ряды Emperes клана! Ты такое сообщение хочешь от меня?",
    "Хуле приебались, дайте отдохнуть",
    "Человеческий мозг произошел от грецкого ореха.",
    "Куплю винчестер. Жесткие диски не предлагать.",
    "Уфффффььь, заеееееббббалсяяяя.....",
    "Каждый человек по-своему прав, а по-моему — нет.",
    "Press any key to continue or any other key to exit...",
    "Хуле смотришь? Кофе на клавиатуру тоже вирус пролил?",
    "Когда в руках молоток, все вокруг кажется гвоздями.",
    "Дареному провайдеру в канал не смотрят.",
    "Склероз — прекрасная болезнь! Ничего не болит и каждый день — новости...",
    "Хороший хирург поможет плохому танцору.",
    "Хуже всего на производительность влияют попытки ее увеличить.",
    "Не будите спящего модератора!",
    "Когда мне понадобится узнать ваше мнение, я вам его скажу!",
    "Контролер: «У кого месячные, предъявляем!».",
    "Меняю комнатную собачку на двухкомнатную.",
    "Зеркало — это средство коммуникации с умным человеком.",
    "Если все вокруг заплевано и жизнь в дерьме, может, стоит протереть очки?",
    "Windows — как самолет: тошнит, а выйти некуда!",
    "У Татьяны такие умелые руки... Она десять лет работала дояркой!",
    "Не все то пиво, что желтое и пенится...",
    "Чем шире угол зрения, тем он тупее...",
    "Красиво жить не запретишь, но помешать можно!",
    "Продаю недорого монсерат кобылий.",
    "Хотя извилин не видно, но когда их нет, это очень заметно.",
    "Чем толще наши морды — тем теснее наши ряды.",
    "Придумают же люди... Актовый зал, половая тряпка....",
    "Даже самые красивые ножки растут из жопы.",
    "Не украшайте забор своей писаниной! Писайте, пожалуйста, где-нибудь подальше!",
    "Однажды Карлсон надел штаны наизнанку. Так появилась мясорубка.",
    "Продается компьютерная мышь, пробег 1500 км.",
    "Отправь sms с текстом «Ты где?» на любой номер в 4 часа ночи и получи прикольную рифму на свой мобильник.",
    "Когда есть мозги — это хорошо! А когда их нет, то об этом не задумываешься.",
]

REMINDER_TEMPLATE = "Напоминаю, что сегодня у нас:\n{km_today}"

# ====== MarkdownV2 escaping ======
MDV2_SPECIALS = r"_*[]()~`>#+-=|{}.!\\"
def esc_md(s: str) -> str:
    out = []
    for ch in s:
        out.append("\\" + ch if ch in MDV2_SPECIALS else ch)
    return "".join(out)

@dataclass
class Reminder:
    text: str
    fire_at: datetime
    fired: bool = False

@dataclass
class BotState:
    feed_boss: Optional[feedparser.FeedParserDict] = None
    feed_siege: Optional[feedparser.FeedParserDict] = None
    feed_tw: Optional[feedparser.FeedParserDict] = None
    attention: List[Reminder] = field(default_factory=list)
    km_today: Optional[str] = None

# ====== RSS ======
async def refresh_feeds(state: BotState) -> None:
    logging.info("Refreshing RSS feeds")
    try:
        feeds = await asyncio.gather(
            asyncio.to_thread(feedparser.parse, FEED_URLS["boss"]),
            asyncio.to_thread(feedparser.parse, FEED_URLS["siege"]),
            asyncio.to_thread(feedparser.parse, FEED_URLS["tw"]),
        )
    except Exception:
        logging.exception("Failed to refresh RSS feeds")
        return

    state.feed_boss, state.feed_siege, state.feed_tw = feeds
    for name, feed in zip(("boss", "siege", "tw"), feeds):
        if getattr(feed, "bozo", 0):
            logging.warning(
                "Feed %s reported parsing problems: %s",
                name,
                getattr(feed, "bozo_exception", "unknown"),
            )

def extract_entry_date(entry) -> Optional[datetime]:
    t = entry.get("published_parsed") or entry.get("updated_parsed")
    if t:
        return datetime(t.tm_year, t.tm_mon, t.tm_mday, tzinfo=TZ)
    return None

def check_boss_resp(find_name: str, offset_days: int, label: str, feed) -> Optional[dict]:
    if not feed:
        return None
    for entry in getattr(feed, "entries", []):
        if entry.get("title") == find_name:
            base_date = extract_entry_date(entry)
            if base_date is None:
                continue
            resp_date = (base_date + timedelta(days=offset_days)).date()
            day_label = DAY_NAMES[(resp_date.weekday() + 1) % 7]
            return {"date": resp_date.strftime(DATE_FMT), "day": day_label, "boss": label}
    return None

def _mk_time_today(h: int, m: int) -> datetime:
    now = datetime.now(TZ)
    return datetime(now.year, now.month, now.day, h, m, tzinfo=TZ)

def prepare_today(events: List[dict]) -> Tuple[str, List[Reminder]]:
    today = datetime.now(TZ).date()
    names: List[str] = []
    reminders: List[Reminder] = []
    for event in events:
        event_date = datetime.strptime(event["date"], DATE_FMT).date()
        if event_date == today and event["boss"] not in names:
            names.append(event["boss"])
            if event["boss"] == "Осады, начало 18.00":
                reminders.append(Reminder("Начинаем сбор на осаду!!!", _mk_time_today(14, 30)))
            elif event["boss"] == "Битвы за земли, начало 20.00":
                reminders.append(Reminder("Начинаем сбор на ТВ!!!", _mk_time_today(16, 30)))
            else:
                reminders.append(Reminder(f"Ждем респ {event['boss']}а!!!", _mk_time_today(15, 0)))
    km_today = "\n".join(names) if names else "Нет КМов, отдыхайте друзья"
    return km_today, reminders

def build_schedule(state: BotState, days: int) -> Optional[str]:
    events = [
        check_boss_resp("Boss Beleth was killed", 5, "Белеф", state.feed_boss),
        check_boss_resp("Boss Beleth was killed", 10, "Белеф", state.feed_boss),
        check_boss_resp("Boss Beleth was killed", 15, "Белеф", state.feed_boss),
        check_boss_resp("Boss Beleth was killed", 20, "Белеф", state.feed_boss),
        check_boss_resp("Boss Beleth was killed", 25, "Белеф", state.feed_boss),
        check_boss_resp("Boss Beleth was killed", 30, "Белеф", state.feed_boss),
        check_boss_resp("Boss Baium was killed", 4, "Баюм", state.feed_boss),
        check_boss_resp("Boss Baium was killed", 8, "Баюм", state.feed_boss),
        check_boss_resp("Boss Baium was killed", 12, "Баюм", state.feed_boss),
        check_boss_resp("Boss Baium was killed", 16, "Баюм", state.feed_boss),
        check_boss_resp("Boss Baium was killed", 20, "Баюм", state.feed_boss),
        check_boss_resp("Boss Baium was killed", 24, "Баюм", state.feed_boss),
        check_boss_resp("Boss Baium was killed", 28, "Баюм", state.feed_boss),
        check_boss_resp("Boss Antharas was killed", 8, "Антарас", state.feed_boss),
        check_boss_resp("Boss Antharas was killed", 16, "Антарас", state.feed_boss),
        check_boss_resp("Boss Antharas was killed", 24, "Антарас", state.feed_boss),
        check_boss_resp("Boss Valakas was killed", 8, "Валакас", state.feed_boss),
        check_boss_resp("Boss Valakas was killed", 16, "Валакас", state.feed_boss),
        check_boss_resp("Boss Valakas was killed", 24, "Валакас", state.feed_boss),
        check_boss_resp("The siege of Rune has ended", 14, "Осады, начало 18.00", state.feed_siege),
        check_boss_resp("Territory wars has ended", 14, "Битвы за земли, начало 20.00", state.feed_tw),
        check_boss_resp("The siege of Rune has ended", 28, "Осады, начало 18.00", state.feed_siege),
        check_boss_resp("Territory wars has ended", 28, "Битвы за земли, начало 20.00", state.feed_tw),
    ]
    events = [e for e in events if e]
    if not events:
        state.attention = []
        state.km_today = "Нет КМов, отдыхайте друзья"
        return None

    events.sort(key=lambda item: datetime.strptime(item["date"], DATE_FMT))
    km_today, reminders = prepare_today(events)
    state.attention = reminders
    state.km_today = km_today

    limit_date = datetime.now(TZ) + timedelta(days=days)
    lines = [f"*{esc_md('Расписание КМ на ближайшие ' + str(days) + ' дней:')}*"]
    for event in events:
        event_date = datetime.strptime(event["date"], DATE_FMT)
        if event_date <= limit_date:
            lines.append(f"*{esc_md(event['date'])}* _{esc_md(event['day'] + ' ' + event['boss'])}_")
    lines.append("")
    lines.append(f"*{esc_md('Сегодня у нас:')}*")
    lines.append(esc_md(km_today))
    return "\n".join(lines)

# ====== sending with rate-limit respect ======
async def send_to_chats(bot, chat_ids: List[int], text: str, parse_mode: Optional[ParseMode] = ParseMode.MARKDOWN_V2) -> None:
    for chat_id in chat_ids:
        sent = False
        while not sent:
            try:
                await bot.send_message(chat_id=chat_id, text=text, parse_mode=parse_mode)
                sent = True
                await asyncio.sleep(0.05)
            except RetryAfter as e:
                await asyncio.sleep(e.retry_after + 0.1)
            except Exception:
                logging.exception("Failed to deliver message to chat %s", chat_id)
                break

# ====== commands ======
async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.message is None:
        return
    txt = "*Тебя приветствует чат-бот, который отслеживает КМы для пачки Болгары ТМ Emperes клана.*\nДля получения информации о КМах используй команду /sbor"
    await update.message.reply_text(txt, parse_mode=ParseMode.MARKDOWN_V2)

async def sbor_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.message is None:
        return
    state: BotState = context.application.bot_data["state"]
    schedule = build_schedule(state, 30) if (state.feed_boss and state.feed_siege and state.feed_tw) else None
    if not schedule:
        await refresh_feeds(state)
        schedule = build_schedule(state, 30)
    if schedule:
        await update.message.reply_text(schedule, parse_mode=ParseMode.MARKDOWN_V2)
    else:
        await update.message.reply_text("Не удалось получить расписание. Попробуйте позже.")

async def joke_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.message is None:
        return
    await update.message.reply_text(random.choice(JOKES))

# ====== Admin send ======
async def adminsend_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.message is None:
        return
    context.chat_data["admin_mode"] = True
    await update.message.reply_text("Режим отправки: пришлите текст, я перешлю его в группу Болгары.")

async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.message
    if not message or not message.text:
        return
    if not context.chat_data.get("admin_mode"):
        return
    context.chat_data["admin_mode"] = False
    try:
        await context.bot.send_message(
            chat_id=PAPIS_DETI_GROUP,
            text=esc_md(message.text),
            parse_mode=ParseMode.MARKDOWN_V2,
        )
        await message.reply_text("✅ Отправлено в группу.")
    except Exception:
        logging.exception("Failed to forward admin message from chat %s", message.chat_id)
        await message.reply_text("❌ Не удалось отправить.")

# ====== scheduled jobs ======
async def job_show_info(context: ContextTypes.DEFAULT_TYPE):
    state: BotState = context.application.bot_data["state"]
    schedule = build_schedule(state, 7)
    if schedule:
        await send_to_chats(context.bot, INFO_GROUPS, schedule)

async def job_reminder_broadcast(context: ContextTypes.DEFAULT_TYPE):
    state: BotState = context.application.bot_data["state"]
    if state.km_today is None:
        _ = build_schedule(state, 7)
    reminder_text = REMINDER_TEMPLATE.format(km_today=state.km_today or "Нет КМов, отдыхайте друзья")
    msg = esc_md(reminder_text)
    await context.bot.send_message(chat_id=PAPIS_DETI_GROUP, text=msg, parse_mode=ParseMode.MARKDOWN_V2)
    await send_to_chats(context.bot, REMINDER_GROUPS, msg)

async def job_refresh_feeds(context: ContextTypes.DEFAULT_TYPE):
    await refresh_feeds(context.application.bot_data["state"])

async def job_tick_attention(context: ContextTypes.DEFAULT_TYPE):
    state: BotState = context.application.bot_data["state"]
    now = datetime.now(TZ)
    for r in state.attention:
        if not r.fired and now >= r.fire_at:
            r.fired = True
            txt = esc_md(r.text)
            await send_to_chats(context.bot, INFO_GROUPS, f"*{esc_md('Напоминание')}*\n{txt}", parse_mode=ParseMode.MARKDOWN_V2)

async def post_init(application: Application) -> None:
    await application.bot.set_my_commands(
        [
            ("start", "Начальное приветствие"),
            ("sbor", "Расписание КМ на 30 дней"),
            ("joke", "Травануть анекдот"),
        ]
    )
    await refresh_feeds(application.bot_data["state"])

def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    application = Application.builder().token(TOKEN).build()
    application.bot_data["state"] = BotState()

    application.add_handler(CommandHandler("start", start_command))
    application.add_handler(CommandHandler("sbor", sbor_command))
    application.add_handler(CommandHandler("joke", joke_command))
    application.add_handler(CommandHandler("adminsend", adminsend_command))
    application.add_handler(MessageHandler(filters.TEXT, handle_text))

    jq = application.job_queue
    jq.run_daily(job_refresh_feeds, dtime(0, 10, tzinfo=TZ))   # 00:10 MSK
    jq.run_daily(job_show_info,     dtime(6, 0, tzinfo=TZ))    # 06:00 MSK
    jq.run_daily(job_reminder_broadcast, dtime(10, 0, tzinfo=TZ))  # 10:00 MSK
    jq.run_daily(job_reminder_broadcast, dtime(15, 0, tzinfo=TZ))  # 15:00 MSK
    jq.run_repeating(job_tick_attention, interval=30, first=0)

    application.post_init = post_init
    application.run_polling()

if __name__ == "__main__":
    main()
