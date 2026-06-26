# 🌐 OneTap Translator

> Smart translation for Telegram channels. One click, instant Persian translation.
> Developed by [@iTzfarbod](https://t.me/iTzfarbod) with love 💕

---

## ✨ Features

- 📤 **Post to multiple channels** — Add the bot as admin to any channel and manage them all from one place
- 🌐 **One-tap translation** — Every post gets a Translate button; users tap once and see the Persian translation instantly
- ✍️ **Custom or Google translation** — Choose between Google Translate or write your own Persian translation
- 👑 **Super admin panel** — View all channels, users, stats, and manage access
- 🚫 **Block/unblock users** — Restrict access for specific users
- 🗄️ **Persistent database** — Powered by Supabase, data never gets lost on redeploy

---

## 🚀 Deploy

### 1. Clone the repo
```bash
git clone https://github.com/iTzfarbod/OneTap-Translator
cd OneTap-Translator
```

### 2. Install dependencies
```bash
pip install -r requirements.txt
```

### 3. Set environment variables
| Variable | Description |
|---|---|
| `BOT_TOKEN` | Your Telegram bot token from [@BotFather](https://t.me/BotFather) |
| `SUPER_ADMIN_ID` | Your Telegram numeric user ID (get it from [@userinfobot](https://t.me/userinfobot)) |
| `ADMIN_PASSWORD` | Password for the admin panel |
| `SUPABASE_URL` | Your Supabase project URL |
| `SUPABASE_KEY` | Your Supabase secret key |

### 4. Run
```bash
python OneTap_Translator.py
```

---

## ☁️ Hosted Deployment (Free)

This bot is designed to run on **[Render](https://render.com)** for free:

1. Fork this repo
2. Connect to Render → New Web Service
3. Add environment variables in Render dashboard
4. Deploy!

To keep the bot alive 24/7, add your Render URL to **[UptimeRobot](https://uptimerobot.com)** with a 5-minute interval.

---

## 🗄️ Database

This bot uses **[Supabase](https://supabase.com)** (free tier) for persistent storage.

Run this SQL in your Supabase SQL Editor to create the required tables:

```sql
CREATE TABLE channels (
  channel_id TEXT PRIMARY KEY,
  channel_title TEXT,
  channel_username TEXT,
  owner_id BIGINT,
  owner_name TEXT,
  post_count INTEGER DEFAULT 0,
  added_at TEXT
);

CREATE TABLE blocked_users (
  user_id BIGINT PRIMARY KEY
);

CREATE TABLE translations (
  msg_id TEXT PRIMARY KEY,
  translation TEXT
);
```

---

## 📖 How to Use

1. Add the bot as **admin** to your Telegram channel
2. The bot will notify you that the channel was detected
3. Send `/start` in private chat with the bot
4. Tap **📤 Send Message** and choose your channel
5. Send your English text
6. Choose **Google Translate** or **Custom translation**
7. The post goes live with a 🌐 Translate button for your audience

---

## 🛡️ Admin Panel

Send `/admin` to the bot and enter your password to access:

- 📋 List of all registered channels
- 👥 List of all users with stats
- 🚫 Block or unblock any user


---

## 📄 License

MIT License — feel free to use, modify, and distribute.

