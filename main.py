import os
import asyncio
import sqlite3
from datetime import datetime
from dotenv import load_dotenv
from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.fsm.state import StatesGroup, State
from aiogram.fsm.context import FSMContext

load_dotenv()
TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))
CARD_NUMBER = os.getenv("CARD_NUMBER", "شماره کارت هنوز تنظیم نشده")
CARD_OWNER = os.getenv("CARD_OWNER", "نام صاحب کارت")
DB = os.getenv("DB_PATH", "wg_shop.db")

PRODUCTS = {
    "wg20": {"name": "۲۰ گیگ وایرگارد", "sell": 150000, "cost": 118000, "volume": "20GB"},
    "wg50": {"name": "۵۰ گیگ وایرگارد گیمینگ 🎮", "sell": 350000, "cost": 296000, "volume": "50GB"},
}

def db():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    return con

def init_db():
    with db() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS orders (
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
        )""")

def money(n):
    return f"{n:,}".replace(",", "٬") + " تومان"

def is_admin(user_id):
    return user_id == ADMIN_ID and ADMIN_ID != 0

def home_keyboard(user_id):
    rows = [
        [InlineKeyboardButton(text="🛍 خرید سرویس", callback_data="shop")],
        [InlineKeyboardButton(text="📦 سفارش‌های من", callback_data="my_orders"),
         InlineKeyboardButton(text="ℹ️ راهنما", callback_data="help")],
        [InlineKeyboardButton(text="🎧 پشتیبانی", url="https://t.me/WGStoreADMIN")]
    ]
    if is_admin(user_id):
        rows.append([InlineKeyboardButton(text="🛠 پنل مدیریت", callback_data="admin")])
    return InlineKeyboardMarkup(inline_keyboard=rows)

def products_keyboard():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f'{p["name"]} | {money(p["sell"])}', callback_data=f"buy:{k}")]
        for k, p in PRODUCTS.items()
    ] + [[InlineKeyboardButton(text="🔙 بازگشت", callback_data="home")]])

class AdminFlow(StatesGroup):
    config = State()

bot = Bot(TOKEN)
dp = Dispatcher()

@dp.message(CommandStart())
async def start(message: Message):
    await message.answer(
        "🟢 به فروشگاه <b>WG SHOP</b> خوش اومدی!\n\n"
        "برای خرید سرویس وایرگارد از دکمه زیر استفاده کن.",
        reply_markup=home_keyboard(message.from_user.id),
        parse_mode="HTML"
    )

@dp.message(Command("id"))
async def show_id(message: Message):
    await message.answer(f"شناسه تلگرام شما:\n<code>{message.from_user.id}</code>", parse_mode="HTML")

@dp.callback_query(F.data == "home")
async def home(call: CallbackQuery):
    await call.message.edit_text("🟢 منوی اصلی WG SHOP", reply_markup=home_keyboard(call.from_user.id))
    await call.answer()

@dp.callback_query(F.data == "shop")
async def shop(call: CallbackQuery):
    await call.message.edit_text("🛍 <b>محصول موردنظرت رو انتخاب کن:</b>", reply_markup=products_keyboard(), parse_mode="HTML")
    await call.answer()

@dp.callback_query(F.data.startswith("buy:"))
async def buy(call: CallbackQuery):
    key = call.data.split(":", 1)[1]
    if key not in PRODUCTS:
        await call.answer("محصول پیدا نشد.", show_alert=True)
        return
    p = PRODUCTS[key]
    with db() as con:
        cur = con.execute(
            "INSERT INTO orders(user_id, username, product_key, amount, cost, status, created_at) VALUES(?,?,?,?,?,?,?)",
            (call.from_user.id, call.from_user.username or "", key, p["sell"], p["cost"], "awaiting_receipt", datetime.now().isoformat(timespec="seconds"))
        )
        order_id = cur.lastrowid
    text = (
        f"🧾 <b>سفارش شماره #{order_id}</b>\n\n"
        f"محصول: {p['name']}\n"
        f"مبلغ قابل پرداخت: <b>{money(p['sell'])}</b>\n\n"
        f"💳 شماره کارت: <code>{CARD_NUMBER}</code>\n"
        f"👤 به نام: {CARD_OWNER}\n\n"
        "بعد از پرداخت، عکس رسید یا فایل رسید رو همین‌جا ارسال کن.\\n"
        "🎧 پشتیبانی: @WGStoreADMIN"
    )
    await call.message.edit_text(text, parse_mode="HTML", reply_markup=InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🎧 پشتیبانی", url="https://t.me/WGStoreADMIN")],
        [InlineKeyboardButton(text="🔙 بازگشت به محصولات", callback_data="shop")]
    ]))
    await call.answer("سفارش ثبت شد.")

@dp.message(F.photo | F.document)
async def receipt(message: Message):
    with db() as con:
        order = con.execute(
            "SELECT * FROM orders WHERE user_id=? AND status='awaiting_receipt' ORDER BY id DESC LIMIT 1",
            (message.from_user.id,)
        ).fetchone()
        if not order:
            await message.answer("سفارشِ در انتظار رسیدی نداری. از منوی خرید، اول سفارش ثبت کن.")
            return
        is_photo = bool(message.photo)
        file_id = message.photo[-1].file_id if is_photo else message.document.file_id
        con.execute("UPDATE orders SET receipt_file_id=?, status='receipt_submitted' WHERE id=?", (file_id, order["id"]))
    p = PRODUCTS[order["product_key"]]
    admin_kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ تأیید پرداخت", callback_data=f"approve:{order['id']}"),
         InlineKeyboardButton(text="❌ رد رسید", callback_data=f"reject:{order['id']}")]
    ])
    if ADMIN_ID:
        caption = (
            f"🧾 رسید سفارش #{order['id']}\n"
            f"کاربر: {message.from_user.full_name} (@{message.from_user.username or 'ندارد'})\n"
            f"شناسه: {message.from_user.id}\n"
            f"محصول: {p['name']}\nمبلغ: {money(order['amount'])}"
        )
        if is_photo:
            await bot.send_photo(ADMIN_ID, file_id, caption=caption, reply_markup=admin_kb)
        else:
            await bot.send_document(ADMIN_ID, file_id, caption=caption, reply_markup=admin_kb)
    await message.answer("✅ رسیدت ثبت شد. بعد از بررسی مدیر، نتیجه بهت اطلاع داده می‌شه.")

@dp.callback_query(F.data.startswith("approve:"))
async def approve(call: CallbackQuery):
    if not is_admin(call.from_user.id):
        await call.answer("دسترسی ندارید.", show_alert=True)
        return
    oid = int(call.data.split(":")[1])
    with db() as con:
        order = con.execute("SELECT * FROM orders WHERE id=?", (oid,)).fetchone()
        if not order or order["status"] != "receipt_submitted":
            await call.answer("این سفارش قابل تأیید نیست.", show_alert=True)
            return
        con.execute("UPDATE orders SET status='paid' WHERE id=?", (oid,))
    await bot.send_message(order["user_id"], f"✅ پرداخت سفارش #{oid} تأیید شد.\nکانفیگت به‌زودی توسط پشتیبانی ارسال می‌شه.")
    await call.message.edit_reply_markup(reply_markup=None)
    await call.answer("پرداخت تأیید شد. حالا کانفیگ را ارسال کن.")

@dp.callback_query(F.data.startswith("reject:"))
async def reject(call: CallbackQuery):
    if not is_admin(call.from_user.id):
        await call.answer("دسترسی ندارید.", show_alert=True)
        return
    oid = int(call.data.split(":")[1])
    with db() as con:
        order = con.execute("SELECT * FROM orders WHERE id=?", (oid,)).fetchone()
        if not order or order["status"] != "receipt_submitted":
            await call.answer("این سفارش قابل رد نیست.", show_alert=True)
            return
        con.execute("UPDATE orders SET status='rejected' WHERE id=?", (oid,))
    await bot.send_message(order["user_id"], f"❌ رسید سفارش #{oid} تأیید نشد. لطفاً با پشتیبانی تماس بگیر یا رسید صحیح ارسال کن.")
    await call.message.edit_reply_markup(reply_markup=None)
    await call.answer("رسید رد شد.")

@dp.message(Command("sendconfig"))
async def send_config_help(message: Message):
    if not is_admin(message.from_user.id):
        return
    await message.answer("برای ارسال کانفیگ:\n<code>/config شماره_سفارش متن_کانفیگ</code>\nمثال:\n<code>/config 12 [متن کانفیگ]</code>", parse_mode="HTML")

@dp.message(Command("config"))
async def send_config(message: Message):
    if not is_admin(message.from_user.id):
        return
    parts = message.text.split(maxsplit=2)
    if len(parts) < 3:
        await message.answer("فرمت درست: /config شماره_سفارش متن_کانفیگ")
        return
    try:
        oid = int(parts[1])
    except ValueError:
        await message.answer("شماره سفارش باید عدد باشد.")
        return
    config_text = parts[2]
    with db() as con:
        order = con.execute("SELECT * FROM orders WHERE id=?", (oid,)).fetchone()
        if not order or order["status"] != "paid":
            await message.answer("سفارش پیدا نشد یا پرداخت آن تأیید نشده.")
            return
        con.execute("UPDATE orders SET status='delivered', config=? WHERE id=?", (config_text, oid))
    await bot.send_message(order["user_id"], f"🎉 کانفیگ سفارش #{oid}\n\n<code>{config_text}</code>\n\nاز خریدت ممنونیم 💚", parse_mode="HTML")
    await message.answer(f"✅ کانفیگ سفارش #{oid} ارسال شد.")

@dp.callback_query(F.data == "my_orders")
async def my_orders(call: CallbackQuery):
    with db() as con:
        rows = con.execute("SELECT * FROM orders WHERE user_id=? ORDER BY id DESC LIMIT 10", (call.from_user.id,)).fetchall()
    if not rows:
        text = "هنوز سفارشی ثبت نکردی."
    else:
        status_names = {
            "awaiting_receipt": "در انتظار رسید", "receipt_submitted": "در انتظار بررسی",
            "paid": "پرداخت‌شده؛ در انتظار کانفیگ", "delivered": "تحویل‌شده", "rejected": "رسید ردشده"
        }
        lines = ["📦 <b>آخرین سفارش‌های تو:</b>"]
        for r in rows:
            p = PRODUCTS.get(r["product_key"], {"name": "محصول"})
            lines.append(f"#{r['id']} — {p['name']} — {money(r['amount'])}\nوضعیت: {status_names.get(r['status'], r['status'])}")
        text = "\n\n".join(lines)
    await call.message.edit_text(text, parse_mode="HTML", reply_markup=home_keyboard(call.from_user.id))
    await call.answer()

@dp.callback_query(F.data == "help")
async def help_user(call: CallbackQuery):
    await call.message.edit_text(
        "ℹ️ <b>راهنمای خرید</b>\n"
        "۱) سرویس رو انتخاب کن.\n۲) مبلغ رو به کارت اعلام‌شده واریز کن.\n"
        "۳) عکس رسید رو همین‌جا بفرست.\n۴) بعد از تأیید مدیر، کانفیگ به‌صورت دستی برات ارسال می‌شه.\n\n"
        "⚠️ تا قبل از تأیید پرداخت، کانفیگ ارسال نمی‌شه.",
        parse_mode="HTML", reply_markup=home_keyboard(call.from_user.id)
    )
    await call.answer()

@dp.callback_query(F.data == "admin")
async def admin_panel(call: CallbackQuery):
    if not is_admin(call.from_user.id):
        await call.answer("دسترسی ندارید.", show_alert=True)
        return
    with db() as con:
        total = con.execute("SELECT COUNT(*) n FROM orders").fetchone()["n"]
        paid = con.execute("SELECT COUNT(*) n FROM orders WHERE status IN ('paid','delivered')").fetchone()["n"]
        profit = con.execute("SELECT COALESCE(SUM(amount-cost),0) s FROM orders WHERE status IN ('paid','delivered')").fetchone()["s"]
        pending = con.execute("SELECT COUNT(*) n FROM orders WHERE status='receipt_submitted'").fetchone()["n"]
    await call.message.edit_text(
        f"🛠 <b>پنل مدیریت WG SHOP</b>\n\n"
        f"کل سفارش‌ها: {total}\nپرداخت تأییدشده: {paid}\nرسیدهای در انتظار: {pending}\n"
        f"سود ناخالص فروش‌های تأییدشده/تحویل‌شده: {money(profit)}\n\n"
        f"برای ارسال کانفیگ از دستور /config استفاده کن.",
        parse_mode="HTML", reply_markup=home_keyboard(call.from_user.id)
    )
    await call.answer()

async def main():
    if not TOKEN:
        raise RuntimeError("BOT_TOKEN در فایل .env تنظیم نشده است.")
    if not ADMIN_ID:
        raise RuntimeError("ADMIN_ID در فایل .env تنظیم نشده است.")
    init_db()
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())