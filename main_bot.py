# main_bot.py
import logging
import asyncio
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, MessageHandler, filters, ContextTypes
from telegram.constants import ParseMode
from core_solver import QureoClient, SPXClient
import database as db

BOT_TOKEN = "9206916414:AAEr1PFbSOuR2NjbkuvRTMuat_I3UnfR-Tw"
ADMIN_ID = 9067196275 # ضع الـ ID الخاص بك
OWNER_USERNAME = "@f_v_o12"

logging.basicConfig(format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO)

solve_queue = asyncio.Queue()

async def queue_worker():
    while True:
        task = await solve_queue.get()
        try:
            await task['func']()
        except Exception as e:
            logging.error(f"Queue Error: {e}")
        finally:
            solve_queue.task_done()

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    mention = f"@{user.username}" if user.username else user.first_name
    attempts, is_banned = db.get_user_attempts(user.id)
    
    if is_banned:
        await update.message.reply_text("⛔ أنت محظور من استخدام البوت.")
        return
    
    keyboard = [
        [InlineKeyboardButton("📚 أولى بكالوريا", callback_data="g1"), InlineKeyboardButton("📚 ثانية بكالوريا", callback_data="g2")],
        [InlineKeyboardButton("🛠️ ثانوي فني", callback_data="tech")],
        [InlineKeyboardButton(f"🎉 المسابقة (محاولاتك: {attempts})", callback_data="contest_menu")],
        [InlineKeyboardButton("🆘 الدعم الفني", callback_data="support")]
    ]
    text = f"👋 أهلاً بك يا {mention}!\n\nلديك **{attempts}** محاولة متاحة."
    
    if update.message: 
        await update.message.reply_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode=ParseMode.MARKDOWN)
    else: 
        await update.callback_query.message.edit_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode=ParseMode.MARKDOWN)

async def menu_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data
    
    if data == "g1" or data == "tech":
        context.user_data['target'] = 'js'
        await query.message.edit_text("🔐 أرسل البيانات في رسالة واحدة:\n`ID الباسورد`", parse_mode=ParseMode.MARKDOWN)
    elif data == "g2":
        kb = [[InlineKeyboardButton("JavaScript", callback_data="ask_js")], [InlineKeyboardButton("Python", callback_data="ask_py")], [InlineKeyboardButton("ثقافة مالية (SPX)", callback_data="ask_spx")], [InlineKeyboardButton("↩️ رجوع", callback_data="back")]]
        await query.message.edit_text("اختر المادة لثانية بكالوريا:", reply_markup=InlineKeyboardMarkup(kb))
    elif data in ["ask_js", "ask_py", "ask_spx"]:
        context.user_data['target'] = data.replace("ask_", "")
        await query.message.edit_text("🔐 أرسل البيانات:\n`ID الباسورد`", parse_mode=ParseMode.MARKDOWN)
    elif data == "contest_menu":
        context.user_data['awaiting_contest'] = True
        await query.message.edit_text("🎉 **المسابقة:**\nأرسل كود المسابقة الآن.", parse_mode=ParseMode.MARKDOWN)
    elif data == "support":
        await query.message.edit_text(f"🆘 للدعم: {OWNER_USERNAME}")
    elif data == "back":
        await start(update, context)

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    text = update.message.text.strip()
    
    if context.user_data.get('awaiting_contest'):
        context.user_data['awaiting_contest'] = False
        success, msg = db.redeem_contest(text, uid)
        if success:
            await update.message.reply_text(f"✅ {msg}")
            await start(update, context)
        else:
            await update.message.reply_text(f"❌ {msg}")
        return

    target = context.user_data.get('target')
    if not target: return
        
    parts = text.split()
    if len(parts) < 2:
        await update.message.reply_text("❌ خطأ! أرسل الـ ID والباسورد مفصولين بمسافة.")
        return
        
    student_id, password = parts[0], " ".join(parts[1:])
    attempts, is_banned = db.get_user_attempts(uid)
    
    if attempts <= 0:
        await update.message.reply_text(f"⚠️ **لقد استنفدت محاولاتك!**\n\nتواصل مع: {OWNER_USERNAME}\nID: `{uid}`", parse_mode=ParseMode.MARKDOWN)
        return
        
    try: await update.message.delete()
    except: pass
    
    msg = await update.message.reply_text("⏳ جاري وضعك في الطابور...")
    
    async def process_solve():
        try:
            db.deduct_attempt(uid)
            report = []
            name = ""
            
            if target in ["js", "py"]:
                q = QureoClient()
                await asyncio.to_thread(q.login, student_id, password)
                course = q.find_course("javascript" if target=="js" else "python")
                if not course: 
                    db.refund_attempt(uid)
                    await msg.edit_text("❌ **لم يتم العثور على الدورة في حسابك.**")
                    return
                
                def sync_status(txt):
                    asyncio.run_coroutine_threadsafe(msg.edit_text(f"⚙️ {txt}"), context.application.loop)
                    
                report = await asyncio.to_thread(q.run_course, course, "Course", sync_status)
                name = "JavaScript" if target=="js" else "Python"
                
            elif target == "spx":
                s = SPXClient()
                await asyncio.to_thread(s.login, student_id, password)
                def sync_status_spx(txt):
                    asyncio.run_coroutine_threadsafe(msg.edit_text(f"⚙️ {txt}"), context.application.loop)
                report = await asyncio.to_thread(s.run_all, sync_status_spx)
                name = "الثقافة المالية"
            
            if not report:
                db.refund_attempt(uid)
                await msg.edit_text("❌ **فشل جلب البيانات من المنصة.**")
                return

            perfect = sum(1 for r in report if "PERFECT" in r)
            total = len(report)
            
            success_text = f"🎉 تم إنهاء {name} بنجاح!\n━━━━━━━━━━━━━━━━━━━━\n👤 كود: {student_id}\n📸 أرسل صورة النتيجة للمالك: {OWNER_USERNAME}\n\n🏅 تحقق المنصة: {perfect}/{total} فصل مكتمل\n━━━━━━━━━━━━━━━━━━━━\n📝 ملخص النشاط:\n"
            rep_text = "\n".join(report)
            if len(rep_text) > 3500: rep_text = rep_text[:3500] + "\n... (باقي الفصول مخفية)"
                
            await msg.edit_text(success_text + rep_text, parse_mode=ParseMode.MARKDOWN)
            
        except Exception as e:
            db.refund_attempt(uid)
            await msg.edit_text(f"❌ **حدث خطأ:**\n`{str(e)}`\n\n(تم إرجاع المحاولة)", parse_mode=ParseMode.MARKDOWN)
        finally:
            context.user_data.clear()

    await solve_queue.put({'func': process_solve})
    await msg.edit_text("⏳ **أنت الآن في الطابور...**")

async def admin_panel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID: return
    kb = [[InlineKeyboardButton("➕ إنشاء مسابقة", callback_data="admin_create")]]
    await update.message.reply_text("👑 **لوحة تحكم الأدمن**", reply_markup=InlineKeyboardMarkup(kb), parse_mode=ParseMode.MARKDOWN)

async def admin_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    if query.data == "admin_create":
        import random, time
        codes = [f"MEDO-{random.randint(1000, 9999)}" for _ in range(4)]
        db.create_contest(codes)
        text = "✅ **مسابقة جديدة:**\n\n" + "\n".join([f"`{c}`" for c in codes])
        await query.message.edit_text(text, parse_mode=ParseMode.MARKDOWN)

async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    await update.message.reply_text("تم الإلغاء.")

async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE):
    logging.error(msg="Exception while handling an update:", exc_info=context.error)

async def post_init(application: Application):
    asyncio.create_task(queue_worker())

def main():
    app = Application.builder().token(BOT_TOKEN).post_init(post_init).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("admin", admin_panel))
    app.add_handler(CommandHandler("cancel", cancel))
    app.add_handler(CallbackQueryHandler(admin_callback, pattern="^admin_create$"))
    app.add_handler(CallbackQueryHandler(menu_handler))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    app.add_error_handler(error_handler)

    print("🚀 النظام يعمل بكامل طاقته...")
    app.run_polling()

if __name__ == '__main__':
    main()
