from splusthon import Client, events, types
import os
import asyncio
import json
from datetime import datetime, timedelta
from splusthon.sessions import StringSession

# دریافت سشن استرینگ از محیط
SESSION_STRING = os.environ.get("SESSION_STRING")
if not SESSION_STRING:
    print("❌ لطفاً SESSION_STRING را در متغیرهای محیطی تنظیم کنید!")
    exit(1)

# ایجاد کلاینت با سشن استرینگ
bot = Client("PatrikBot", session=StringSession(SESSION_STRING))

# دیکشنری‌های ذخیره اطلاعات
warnings = {}
muted_users = {}
group_configs = {}
forbidden_words = {}
user_sessions = {}

# فایل برای ذخیره دائمی
WORDS_FILE = "forbidden_words.json"
CONFIG_FILE = "group_configs.json"

# ============= توابع مدیریت فایل =============
def load_data():
    global forbidden_words, group_configs
    try:
        with open(WORDS_FILE, "r", encoding="utf-8") as f:
            forbidden_words = json.load(f)
    except FileNotFoundError:
        forbidden_words = {}
    
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            group_configs = json.load(f)
    except FileNotFoundError:
        group_configs = {}

def save_words():
    with open(WORDS_FILE, "w", encoding="utf-8") as f:
        json.dump(forbidden_words, f, ensure_ascii=False, indent=2)

def save_configs():
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(group_configs, f, ensure_ascii=False, indent=2)

load_data()

# ============= بررسی عضویت در کانال =============
async def check_channel_join(user_id, chat_id):
    config = group_configs.get(str(chat_id), {})
    if not config.get("force_join", False):
        return True
    
    channel_id = config.get("channel_id")
    if not channel_id:
        return True
    
    try:
        channel = await bot.get_entity(channel_id)
        participants = await bot.get_participants(channel)
        return user_id in [p.id for p in participants]
    except:
        return False

# ============= مدیریت پیام‌ها =============
@bot.on(events.NewMessage)
async def handle_messages(event):
    if event.out:
        return
    
    chat_id = event.chat_id
    user_id = event.sender_id
    user = await bot.get_users(user_id)
    
    if not event.is_group:
        if user_id in user_sessions:
            await handle_private_message(event)
        return
    
    config = group_configs.get(str(chat_id), {})
    
    if not config.get("is_active", False):
        return
    
    admins = config.get("admin_ids", [])
    if user_id in admins:
        return
    
    if config.get("force_join", False):
        if not await check_channel_join(user_id, chat_id):
            channel_link = f"https://splus.ir/patrikbot_channel"
            await event.reply(
                f"⚠️ برای ارسال پیام در این گروه، ابتدا باید در کانال زیر عضو شوید:\n"
                f"{channel_link}\n\n"
                f"پس از عضویت، دوباره تلاش کنید."
            )
            await event.delete()
            return
    
    text = event.raw_text or ""
    
    words = forbidden_words.get(str(chat_id), [])
    for word in words:
        if word.lower() in text.lower():
            await warn_user(chat_id, user_id, user.first_name, f"استفاده از کلمه ممنوعه: {word}")
            await event.delete()
            break
    
    if len(text) > 100 and text.count(" ") < 10:
        await warn_user(chat_id, user_id, user.first_name, "ارسال اسپم")
        await event.delete()

async def handle_private_message(event):
    user_id = event.sender_id
    text = event.raw_text
    
    if user_id not in user_sessions:
        return
    
    session = user_sessions[user_id]
    step = session.get("step")
    chat_id = session.get("chat_id")
    
    if step == "waiting_for_word":
        chat_id_str = str(chat_id)
        if chat_id_str not in forbidden_words:
            forbidden_words[chat_id_str] = []
        
        if text in forbidden_words[chat_id_str]:
            await event.reply(f"⚠️ کلمه '{text}' قبلاً در لیست ممنوعه وجود دارد!")
        else:
            forbidden_words[chat_id_str].append(text)
            save_words()
            await event.reply(f"✅ کلمه '{text}' با موفقیت به لیست ممنوعه اضافه شد!")
        
        del user_sessions[user_id]

@bot.on(events.NewMessage(pattern="/start"))
async def start_command(event):
    if not event.is_group:
        await event.reply("🤖 سلام! من ربات مدیریت گروه پاتریک هستم.\nبرای فعال‌سازی من را به گروه اضافه کن و دستور /start را ارسال کن.")
        return
    
    chat_id = event.chat_id
    user_id = event.sender_id
    chat_id_str = str(chat_id)
    
    try:
        chat = await bot.get_entity(chat_id)
        admins = await bot.get_admins(chat)
        admin_ids = [admin.user_id for admin in admins]
        
        if user_id not in admin_ids:
            await event.reply("❌ فقط مالک گروه می‌تواند ربات را فعال کند!")
            return
        
        if chat_id_str not in group_configs:
            group_configs[chat_id_str] = {
                "is_active": False,
                "admin_ids": admin_ids,
                "owner_id": user_id,
                "force_join": False,
                "channel_id": "patrikbot_channel"
            }
            save_configs()
        
        if not group_configs[chat_id_str].get("is_active", False):
            try:
                channel = await bot.get_entity("patrikbot_channel")
                participants = await bot.get_participants(channel)
                if user_id not in [p.id for p in participants]:
                    keyboard = types.InlineKeyboardMarkup([
                        [types.InlineKeyboardButton("📢 جوین کانال", url="https://splus.ir/patrikbot_channel")],
                        [types.InlineKeyboardButton("✅ عضو شدم", callback_data="joined_channel")]
                    ])
                    await event.reply(
                        "🔒 برای فعال‌سازی ربات، ابتدا باید در کانال زیر عضو شوید:\n"
                        "https://splus.ir/patrikbot_channel\n\n"
                        "پس از عضویت، روی دکمه 'عضو شدم' کلیک کنید.",
                        reply_markup=keyboard
                    )
                    return
            except:
                await event.reply("❌ خطا در بررسی کانال! لطفاً مطمئن شوید کانال وجود دارد.")
                return
            
            group_configs[chat_id_str]["is_active"] = True
            save_configs()
            
            keyboard = types.InlineKeyboardMarkup([
                [types.InlineKeyboardButton("📋 مدیریت گروه‌های من", callback_data="my_groups")],
                [types.InlineKeyboardButton("⚙️ تنظیمات", callback_data="settings")]
            ])
            
            await event.reply(
                "✅ ربات مدیریت گروه پاتریک فعال شد!\n\n"
                "🔹 امکانات ربات:\n"
                "- ۳ بار اخطار قبل از اخراج\n"
                "- تشخیص و حذف اسپم و کلمات نامناسب\n"
                "- جوین اجباری کانال\n"
                "- مدیریت کامل کاربران\n\n"
                "از دکمه‌های زیر برای مدیریت استفاده کنید:",
                reply_markup=keyboard
            )
        else:
            await event.reply("✅ ربات از قبل فعال است!")
            
    except Exception as e:
        await event.reply(f"❌ خطا: {str(e)}")

@bot.on(events.CallbackQuery)
async def callback_handler(event):
    data = event.data
    user_id = event.sender_id
    chat_id = event.chat_id
    chat_id_str = str(chat_id)
    
    if data == "joined_channel":
        try:
            channel = await bot.get_entity("patrikbot_channel")
            participants = await bot.get_participants(channel)
            if user_id in [p.id for p in participants]:
                if chat_id_str in group_configs:
                    group_configs[chat_id_str]["is_active"] = True
                    save_configs()
                    
                    keyboard = types.InlineKeyboardMarkup([
                        [types.InlineKeyboardButton("📋 مدیریت گروه‌های من", callback_data="my_groups")],
                        [types.InlineKeyboardButton("⚙️ تنظیمات", callback_data="settings")]
                    ])
                    
                    await event.edit(
                        "✅ تبریک! ربات با موفقیت فعال شد!\n\n"
                        "از دکمه‌های زیر برای مدیریت استفاده کنید:",
                        reply_markup=keyboard
                    )
                else:
                    await event.answer("❌ خطا! لطفاً مجدداً /start را بزنید.")
            else:
                await event.answer("❌ شما هنوز عضو کانال نشده‌اید! لطفاً ابتدا عضو شوید.", show_alert=True)
        except:
            await event.answer("❌ خطا در بررسی عضویت!", show_alert=True)
    
    elif data == "my_groups":
        user_groups = []
        for gid, config in group_configs.items():
            if user_id in config.get("admin_ids", []):
                try:
                    chat = await bot.get_entity(int(gid))
                    user_groups.append(f"• {chat.title or 'گروه بدون نام'}")
                except:
                    user_groups.append(f"• گروه {gid}")
        
        if user_groups:
            keyboard = types.InlineKeyboardMarkup([
                [types.InlineKeyboardButton("🔙 بازگشت", callback_data="back_to_menu")]
            ])
            await event.edit(
                "📋 **لیست گروه‌های تحت مدیریت شما:**\n\n" + "\n".join(user_groups) + "\n\n"
                "برای مدیریت هر گروه، به آن گروه بروید و از دستورات استفاده کنید.",
                reply_markup=keyboard
            )
        else:
            await event.answer("شما هیچ گروه مدیریتی ندارید!", show_alert=True)
    
    elif data == "settings":
        config = group_configs.get(chat_id_str, {})
        status = "فعال ✅" if config.get("is_active", False) else "غیرفعال ❌"
        force_join = "فعال ✅" if config.get("force_join", False) else "غیرفعال ❌"
        
        keyboard = types.InlineKeyboardMarkup([
            [types.InlineKeyboardButton("🔁 جوین اجباری", callback_data="toggle_force_join")],
            [types.InlineKeyboardButton("➕ اضافه کردن کلمه ممنوعه", callback_data="add_word")],
            [types.InlineKeyboardButton("📋 لیست کلمات ممنوعه", callback_data="list_words")],
            [types.InlineKeyboardButton("🔙 بازگشت", callback_data="back_to_menu")]
        ])
        
        await event.edit(
            f"⚙️ **تنظیمات گروه:**\n\n"
            f"وضعیت ربات: {status}\n"
            f"جوین اجباری کانال: {force_join}\n"
            f"تعداد اخطار مجاز: ۳\n"
            f"مدت بی‌صدایی: ۱ ساعت\n\n"
            f"برای تغییر تنظیمات از دکمه‌ها استفاده کنید:",
            reply_markup=keyboard
        )
    
    elif data == "toggle_force_join":
        if chat_id_str in group_configs:
            current = group_configs[chat_id_str].get("force_join", False)
            group_configs[chat_id_str]["force_join"] = not current
            save_configs()
            
            status = "فعال ✅" if not current else "غیرفعال ❌"
            await event.answer(f"جوین اجباری {status} شد!", show_alert=True)
            await callback_handler(event)
    
    elif data == "add_word":
        user_sessions[user_id] = {
            "step": "waiting_for_word",
            "chat_id": chat_id
        }
        await event.edit(
            "✏️ لطفاً کلمه مورد نظر را در **پیام خصوصی** ربات ارسال کنید.\n\n"
            "🔹 توجه: این کلمه به لیست ممنوعه این گروه اضافه خواهد شد.\n"
            "🔸 برای لغو، دستور /cancel را بفرستید."
        )
        await event.answer("کلمه را در پیام خصوصی بفرستید!", show_alert=True)
    
    elif data == "list_words":
        words = forbidden_words.get(chat_id_str, [])
        if words:
            word_list = "\n".join([f"• {w}" for w in words])
            keyboard = types.InlineKeyboardMarkup([
                [types.InlineKeyboardButton("🔙 بازگشت", callback_data="settings")]
            ])
            await event.edit(
                f"📝 **لیست کلمات ممنوعه این گروه:**\n\n{word_list}\n\n"
                f"تعداد: {len(words)} کلمه",
                reply_markup=keyboard
            )
        else:
            await event.answer("لیست کلمات ممنوعه خالی است!", show_alert=True)
    
    elif data == "back_to_menu":
        keyboard = types.InlineKeyboardMarkup([
            [types.InlineKeyboardButton("📋 مدیریت گروه‌های من", callback_data="my_groups")],
            [types.InlineKeyboardButton("⚙️ تنظیمات", callback_data="settings")]
        ])
        await event.edit(
            "✅ **منوی اصلی ربات پاتریک**\n\n"
            "از دکمه‌های زیر برای مدیریت استفاده کنید:",
            reply_markup=keyboard
        )

async def warn_user(chat_id, user_id, user_name, reason):
    chat_id_str = str(chat_id)
    if chat_id_str not in warnings:
        warnings[chat_id_str] = {}
    if str(user_id) not in warnings[chat_id_str]:
        warnings[chat_id_str][str(user_id)] = []
    
    warnings[chat_id_str][str(user_id)].append(datetime.now())
    
    warnings[chat_id_str][str(user_id)] = [
        w for w in warnings[chat_id_str][str(user_id)] 
        if datetime.now() - w < timedelta(hours=24)
    ]
    
    warn_count = len(warnings[chat_id_str][str(user_id)])
    
    await bot.send_message(
        chat_id,
        f"⚠️ اخطار {warn_count}/3 برای {user_name}\n"
        f"دلیل: {reason}\n"
        f"تعداد اخطارهای باقی‌مانده: {3 - warn_count}"
    )
    
    if warn_count >= 3:
        await kick_user(chat_id, user_id, user_name)

async def kick_user(chat_id, user_id, user_name):
    try:
        await bot.kick_participant(chat_id, user_id)
        await bot.send_message(
            chat_id,
            f"🚫 کاربر {user_name} به دلیل ۳ بار اخطار از گروه اخراج شد!"
        )
        chat_id_str = str(chat_id)
        if chat_id_str in warnings and str(user_id) in warnings[chat_id_str]:
            del warnings[chat_id_str][str(user_id)]
    except Exception as e:
        await bot.send_message(
            chat_id,
            f"❌ خطا در اخراج کاربر: {str(e)}"
        )

@bot.on(events.NewMessage(pattern="/cancel"))
async def cancel_command(event):
    user_id = event.sender_id
    if user_id in user_sessions:
        del user_sessions[user_id]
        await event.reply("✅ عملیات لغو شد!")
    else:
        await event.reply("⚠️ هیچ عملیات فعالی وجود ندارد!")

print("🤖 ربات مدیریت گروه پاتریک در حال اجراست...")
bot.run_until_disconnected()
