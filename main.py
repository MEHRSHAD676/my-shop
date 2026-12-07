import os
import asyncio
import sqlite3
import html
from datetime import datetime

from dotenv import load_dotenv

from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command
from aiogram.types import (
    Message,
    CallbackQuery,
    InlineKeyboardMarkup,
    InlineKeyboardButton
)
from aiogram.fsm.state import StatesGroup, State
from aiogram.fsm.context import FSMContext
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramBadRequest

# =====================================
# WG SHOP - CONFIGURATION
# =====================================

load_dotenv()

TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_ID = int(os.getenv("ADMIN_ID", "7112738205"))

CARD_NUMBER = os.getenv(
    "CARD_NUMBER",
    "6219861426722657"
)

CARD_OWNER = os.getenv(
    "CARD_OWNER",
    "ملکی زاده"
)

SUPPORT_USERNAME = "WGStoreADMIN"
DB = os.getenv("DB_PATH", "wg_shop.db")

if not TOKEN:
    raise RuntimeError("BOT_TOKEN تنظیم نشده است.")

bot = Bot(
    TOKEN,
    default=DefaultBotProperties(parse_mode=ParseMode.HTML)
)

dp = Dispatcher()

# =====================================
# PRODUCTS
# =====================================

PRODUCTS = {
    "wg20": {
        "name": "۲۰ گیگ وایرگارد",
        "sell": 150000,
        "cost": 118000,
        "volume": "20GB"
    },

    "wg50": {
        "name": "۵۰ گیگ وایرگارد گیمینگ 🎮",
        "sell": 350000,
        "cost": 296000,
        "volume": "50GB"
    }
}

# =====================================
# DATABASE
# =====================================

def db():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    return con


def init_db():
    with db() as con:

        con.execute("""
            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                username TEXT,
                product_key TEXT NOT NULL,
                amount INTEGER NOT NULL,
                cost INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT 'awaiting_receipt',
                receipt_file_id TEXT,
                config TEXT,
                created_at TEXT NOT NULL
            )
        """)


def money(n):
    return f"{n:,}".replace(",", "٬") + " تومان"


def is_admin(user_id):
    return user_id == ADMIN_ID


# =====================================
# KEYBOARDS
# =====================================

def home_keyboard(user_id):

    rows = [
        [
            InlineKeyboardButton(
                text="🛍 خرید سرویس",
                callback_data="shop"
            )
        ],
        [
            InlineKeyboardButton(
                text="📦 سفارش‌های من",
                callback_data="my_orders"
            ),
            InlineKeyboardButton(
                text="ℹ️ راهنما",
                callback_data="help"
            )
        ],
        [
            InlineKeyboardButton(
                text="🎧 پشتیبانی",
                callback_data="support"
            )
        ]
    ]

    if is_admin(user_id):
        rows.append([
            InlineKeyboardButton(
                text="🛠 پنل مدیریت",
                callback_data="admin"
            )
        ])

    return InlineKeyboardMarkup(inline_keyboard=rows)


def products_keyboard():

    rows = []

    for key, product in PRODUCTS.items():

        rows.append([
            InlineKeyboardButton(
                text=f"{product['name']} | {money(product['sell'])}",
                callback_data=f"buy:{key}"
            )
        ])

    rows.append([
        InlineKeyboardButton(
            text="🔙 بازگشت",
            callback_data="home"
        )
    ])

    return InlineKeyboardMarkup(inline_keyboard=rows)


def back_keyboard():

    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🔙 منوی اصلی",
                    callback_data="home"
                )
            ]
        ]
    )


# =====================================
# STATES
# =====================================

class SupportFlow(StatesGroup):
    waiting_message = State()


# =====================================
# SAFE EDIT
# =====================================

async def safe_edit(message, text, reply_markup=None):

    try:
        await message.edit_text(
            text,
            reply_markup=reply_markup
        )

    except TelegramBadRequest as e:

        if "message is not modified" not in str(e):
            raise


# =====================================
# START
# =====================================

@dp.message(CommandStart())
async def start(message: Message, state=None):

    await message.answer(
        "🟢 به فروشگاه <b>WG SHOP</b> خوش اومدی!\n\n"
        "🎮 فروش سرویس وایرگارد\n"
        "⚡ تحویل پس از تأیید پرداخت\n"
        "🎧 پشتیبانی آنلاین\n\n"
        "برای شروع از منوی زیر استفاده کن.",
        reply_markup=home_keyboard(message.from_user.id)
    )


@dp.message(Command("id"))
async def show_id(message: Message):

    await message.answer(
        f"شناسه تلگرام شما:\n<code>{message.from_user.id}</code>"
    )


# =====================================
# HOME
# =====================================

@dp.callback_query(F.data == "home")
async def home(call: CallbackQuery):

    await safe_edit(
        call.message,
        "🟢 <b>منوی اصلی WG SHOP</b>\n\n"
        "به فروشگاه خوش آمدید.",
        home_keyboard(call.from_user.id)
    )

    await call.answer()


# =====================================
# SHOP
# =====================================

@dp.callback_query(F.data == "shop")
async def shop(call: CallbackQuery):

    await safe_edit(
        call.message,
        "🛍 <b>محصول موردنظرت رو انتخاب کن:</b>",
        products_keyboard()
    )

    await call.answer()


# =====================================
# BUY
# =====================================

@dp.callback_query(F.data.startswith("buy:"))
async def buy(call: CallbackQuery):

    key = call.data.split(":", 1)[1]

    if key not in PRODUCTS:

        await call.answer(
            "محصول پیدا نشد.",
            show_alert=True
        )
        return

    product = PRODUCTS[key]

    with db() as con:

        cur = con.execute(
            """
            INSERT INTO orders
            (user_id, username, product_key, amount,
             cost, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                call.from_user.id,
                call.from_user.username or "",
                key,
                product["sell"],
                product["cost"],
                "awaiting_receipt",
                datetime.now().isoformat(timespec="seconds")
            )
        )

        order_id = cur.lastrowid

    text = (
        f"🧾 <b>سفارش شماره #{order_id}</b>\n\n"
        f"📦 محصول: {product['name']}\n"
        f"💰 مبلغ: <b>{money(product['sell'])}</b>\n\n"
        f"💳 <b>اطلاعات پرداخت</b>\n"
        f"شماره کارت:\n"
        f"<code>{CARD_NUMBER}</code>\n\n"
        f"👤 صاحب کارت: <b>{html.escape(CARD_OWNER)}</b>\n\n"
        f"⚠️ پس از واریز، تصویر یا فایل رسید را ارسال کن.\n\n"
        f"شماره سفارش شما: #{order_id}"
    )

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🎧 پشتیبانی",
                    url=f"https://t.me/{SUPPORT_USERNAME}"
                )
            ],
            [
                InlineKeyboardButton(
                    text="🔙 بازگشت به محصولات",
                    callback_data="shop"
                )
            ]
        ]
    )

    await safe_edit(
        call.message,
        text,
        keyboard
    )

    await call.answer("سفارش ثبت شد.")


# =====================================
# RECEIPT - PHOTO
# =====================================

@dp.message(F.photo)
async def receipt_photo(message: Message):

    file_id = message.photo[-1].file_id

    await process_receipt(
        message,
        file_id,
        "photo"
    )


# =====================================
# RECEIPT - DOCUMENT
# =====================================

@dp.message(F.document)
async def receipt_document(message: Message):

    file_id = message.document.file_id

    await process_receipt(
        message,
        file_id,
        "document"
    )


# =====================================
# PROCESS RECEIPT
# =====================================

async def process_receipt(message, file_id, file_type):

    with db() as con:

        order = con.execute(
            """
            SELECT * FROM orders
            WHERE user_id=?
            AND status='awaiting_receipt'
            ORDER BY id DESC
            LIMIT 1
            """,
            (message.from_user.id,)
        ).fetchone()

        if not order:

            await message.answer(
                "❌ سفارش در انتظار رسید نداری.\n"
                "ابتدا از منوی خرید سفارش ثبت کن."
            )
            return

        con.execute(
            """
            UPDATE orders
            SET receipt_file_id=?, status='receipt_submitted'
            WHERE id=?
            """,
            (file_id, order["id"])
        )

    product = PRODUCTS[order["product_key"]]

    caption = (
        f"🧾 <b>رسید سفارش #{order['id']}</b>\n\n"
        f"👤 کاربر: {html.escape(message.from_user.full_name)}\n"
        f"🆔 شناسه: <code>{message.from_user.id}</code>\n"
        f"📦 محصول: {product['name']}\n"
        f"💰 مبلغ: {money(order['amount'])}\n\n"
        f"لطفاً پرداخت را بررسی کن."
    )

    admin_keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="✅ تأیید پرداخت",
                    callback_data=f"approve:{order['id']}"
                ),
                InlineKeyboardButton(
                    text="❌ رد رسید",
                    callback_data=f"reject:{order['id']}"
                )
            ]
        ]
    )

    if file_type == "photo":

        await bot.send_photo(
            ADMIN_ID,
            file_id,
            caption=caption,
            reply_markup=admin_keyboard
        )

    else:

        await bot.send_document(
            ADMIN_ID,
            file_id,
            caption=caption,
            reply_markup=admin_keyboard
        )

    await message.answer(
        "✅ رسید شما ثبت شد!\n\n"
        "بعد از بررسی مدیر، نتیجه برای شما ارسال می‌شود."
    )


# =====================================
# APPROVE PAYMENT
# =====================================

@dp.callback_query(F.data.startswith("approve:"))
async def approve(call: CallbackQuery):

    if not is_admin(call.from_user.id):

        await call.answer(
            "دسترسی ندارید.",
            show_alert=True
        )
        return

    oid = int(call.data.split(":")[1])

    with db() as con:

        order = con.execute(
            "SELECT * FROM orders WHERE id=?",
            (oid,)
        ).fetchone()

        if not order or order["status"] != "receipt_submitted":

            await call.answer(
                "این سفارش قابل تأیید نیست.",
                show_alert=True
            )
            return

        con.execute(
            "UPDATE orders SET status='paid' WHERE id=?",
            (oid,)
        )

    await bot.send_message(
        order["user_id"],
        f"✅ پرداخت سفارش #{oid} تأیید شد!\n\n"
        "🎉 سفارش شما وارد مرحله آماده‌سازی شده است.\n"
        "کانفیگ به‌زودی ارسال می‌شود."
    )

    await call.message.edit_reply_markup(
        reply_markup=None
    )

    await call.answer("پرداخت تأیید شد.")


# =====================================
# REJECT PAYMENT
# =====================================

@dp.callback_query(F.data.startswith("reject:"))
async def reject(call: CallbackQuery):

    if not is_admin(call.from_user.id):

        await call.answer(
            "دسترسی ندارید.",
            show_alert=True
        )
        return

    oid = int(call.data.split(":")[1])

    with db() as con:

        order = con.execute(
            "SELECT * FROM orders WHERE id=?",
            (oid,)
        ).fetchone()

        if not order or order["status"] != "receipt_submitted":

            await call.answer(
                "این سفارش قابل رد نیست.",
                show_alert=True
            )
            return

        con.execute(
            "UPDATE orders SET status='rejected' WHERE id=?",
            (oid,)
        )

    await bot.send_message(
        order["user_id"],
        f"❌ رسید سفارش #{oid} تأیید نشد.\n\n"
        "لطفاً با پشتیبانی تماس بگیر و رسید را بررسی کن."
    )

    await call.message.edit_reply_markup(
        reply_markup=None
    )

    await call.answer("رسید رد شد.")


# =====================================
# SUPPORT
# =====================================

@dp.callback_query(F.data == "support")
async def support(call: CallbackQuery, state):

    await state.set_state(
        SupportFlow.waiting_message
    )

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="💬 ورود مستقیم به پشتیبانی",
                    url="https://t.me/WGStoreADMIN"
                )
            ],
            [
                InlineKeyboardButton(
                    text="❌ لغو",
                    callback_data="cancel_support"
                )
            ]
        ]
    )

    await safe_edit(
        call.message,
        "🎧 <b>پشتیبانی WG SHOP</b>\n\n"
        "پیامت رو همین‌جا ارسال کن تا برای مدیر فرستاده بشه.\n\n"
        "یا از دکمه زیر مستقیم با پشتیبانی ارتباط بگیر.",
        keyboard
    )

    await call.answer()


@dp.callback_query(F.data == "cancel_support")
async def cancel_support(call: CallbackQuery, state):

    await state.clear()

    await safe_edit(
        call.message,
        "🟢 منوی اصلی WG SHOP",
        home_keyboard(call.from_user.id)
    )

    await call.answer()


@dp.message(SupportFlow.waiting_message, F.text)
async def support_message(message: Message, state):

    user = message.from_user

    await bot.send_message(
        ADMIN_ID,
        "🎧 <b>پیام جدید پشتیبانی</b>\n\n"
        f"👤 نام: {html.escape(user.full_name)}\n"
        f"🆔 شناسه: <code>{user.id}</code>\n"
        f"📨 پیام:\n{html.escape(message.text)}\n\n"
        f"برای پاسخ:\n"
        f"<code>/reply {user.id} متن پاسخ</code>"
    )

    await message.answer(
        "✅ پیام شما برای پشتیبانی ارسال شد.\n"
        "منتظر پاسخ مدیر باش."
    )

    await state.clear()


# =====================================
# ADMIN REPLY
# =====================================

@dp.message(Command("reply"))
async def admin_reply(message: Message):

    if not is_admin(message.from_user.id):
        return

    parts = message.text.split(maxsplit=2)

    if len(parts) < 3:

        await message.answer(
            "فرمت صحیح:\n"
            "<code>/reply USER_ID متن پاسخ</code>"
        )
        return

    try:
        user_id = int(parts[1])
    except ValueError:

        await message.answer(
            "شناسه کاربر معتبر نیست."
        )
        return

    response = parts[2]

    try:

        await bot.send_message(
            user_id,
            "🎧 <b>پاسخ پشتیبانی WG SHOP</b>\n\n"
            f"{html.escape(response)}"
        )

        await message.answer(
            "✅ پاسخ برای مشتری ارسال شد."
        )

    except Exception as e:

        await message.answer(
            f"❌ ارسال پاسخ ناموفق بود:\n{html.escape(str(e))}"
        )


# =====================================
# MY ORDERS
# =====================================

@dp.callback_query(F.data == "my_orders")
async def my_orders(call: CallbackQuery):

    with db() as con:

        rows = con.execute(
            """
            SELECT * FROM orders
            WHERE user_id=?
            ORDER BY id DESC LIMIT 10
            """,
            (call.from_user.id,)
        ).fetchall()

    status_names = {

        "awaiting_receipt": "در انتظار رسید",

        "receipt_submitted": "در انتظار بررسی",

        "paid": "پرداخت تأیید شده؛ در انتظار کانفیگ",

        "delivered": "تحویل شده",

        "rejected": "رسید رد شده"
    }

    if not rows:

        text = "📦 هنوز سفارشی ثبت نکردی."

    else:

        lines = [
            "📦 <b>آخرین سفارش‌های تو:</b>"
        ]

        for order in rows:

            product = PRODUCTS.get(
                order["product_key"],
                {"name": "محصول"}
            )

            lines.append(
                f"🧾 سفارش #{order['id']}\n"
                f"📦 {product['name']}\n"
                f"💰 {money(order['amount'])}\n"
                f"وضعیت: {status_names.get(order['status'])}"
            )

        text = "\n\n".join(lines)

    await safe_edit(
        call.message,
        text,
        home_keyboard(call.from_user.id)
    )

    await call.answer()


# =====================================
# HELP
# =====================================

@dp.callback_query(F.data == "help")
async def help_user(call: CallbackQuery):

    text = (
        "ℹ️ <b>راهنمای WG SHOP</b>\n\n"
        "۱. محصول موردنظر را انتخاب کن.\n"
        "۲. مبلغ را به شماره کارت اعلام‌شده واریز کن.\n"
        "۳. رسید پرداخت را ارسال کن.\n"
        "۴. مدیر پرداخت را بررسی می‌کند.\n"
        "۵. پس از تأیید، کانفیگ ارسال می‌شود.\n\n"
        "⚠️ تأیید پرداخت خودکار بانکی نیست؛ "
        "مدیر باید واریز را بررسی کند."
    )

    await safe_edit(
        call.message,
        text,
        home_keyboard(call.from_user.id)
    )

    await call.answer()


# =====================================
# ADMIN PANEL
# =====================================

@dp.callback_query(F.data == "admin")
async def admin_panel(call: CallbackQuery):

    if not is_admin(call.from_user.id):

        await call.answer(
            "دسترسی ندارید.",
            show_alert=True
        )
        return

    with db() as con:

        total = con.execute(
            "SELECT COUNT(*) n FROM orders"
        ).fetchone()["n"]

        paid = con.execute(
            """
            SELECT COUNT(*) n FROM orders
            WHERE status IN ('paid','delivered')
            """
        ).fetchone()["n"]

        pending = con.execute(
            """
            SELECT COUNT(*) n FROM orders
            WHERE status='receipt_submitted'
            """
        ).fetchone()["n"]

        profit = con.execute(
            """
            SELECT COALESCE(SUM(amount-cost),0) s
            FROM orders
            WHERE status IN ('paid','delivered')
            """
        ).fetchone()["s"]

    text = (
        "🛠 <b>پنل مدیریت WG SHOP</b>\n\n"
        f"📦 کل سفارش‌ها: {total}\n"
        f"✅ پرداخت تأییدشده: {paid}\n"
        f"⏳ رسیدهای در انتظار: {pending}\n"
        f"💰 سود ناخالص: {money(profit)}\n\n"
        "دستورات مدیریت:\n\n"
        "/reply USER_ID متن - پاسخ پشتیبانی\n"
        "/config ORDER_ID CONFIG - ارسال کانفیگ\n"
        "/id - نمایش شناسه تلگرام"
    )

    await safe_edit(
        call.message,
        text,
        home_keyboard(call.from_user.id)
    )

    await call.answer()


# =====================================
# SEND CONFIGURATION
# =====================================

@dp.message(Command("config"))
async def send_config(message: Message):

    if not is_admin(message.from_user.id):
        return

    parts = message.text.split(maxsplit=2)

    if len(parts) < 3:

        await message.answer(
            "فرمت صحیح:\n"
            "<code>/config ORDER_ID CONFIG</code>"
        )
        return

    try:
        oid = int(parts[1])
    except ValueError:

        await message.answer(
            "شماره سفارش باید عدد باشد."
        )
        return

    config_text = parts[2]

    with db() as con:

        order = con.execute(
            "SELECT * FROM orders WHERE id=?",
            (oid,)
        ).fetchone()

        if not order or order["status"] != "paid":

            await message.answer(
                "❌ سفارش پیدا نشد یا پرداخت آن تأیید نشده."
            )
            return

        con.execute(
            """
            UPDATE orders
            SET status='delivered', config=?
            WHERE id=?
            """,
            (config_text, oid)
        )

    await bot.send_message(
        order["user_id"],
        f"🎉 <b>کانفیگ سفارش #{oid}</b>\n\n"
        f"<code>{html.escape(config_text)}</code>\n\n"
        "از خریدت ممنونیم 💚"
    )

    await message.answer(
        f"✅ کانفیگ سفارش #{oid} ارسال شد."
    )


# =====================================
# MAIN
# =====================================

async def main():

    if not ADMIN_ID:
        raise RuntimeError("ADMIN_ID تنظیم نشده است.")

    init_db()

    print("WG SHOP BOT STARTED SUCCESSFULLY")

    await dp.start_polling(bot)


if __name__ == "__main__":

    try:
        asyncio.run(main())

    finally:
        asyncio.run(bot.session.close())
