# 🏡 Maskan

**Maskan** is a property listing and CRM website for Pakistan. Clients browse homes to buy or rent in Karachi, Lahore, Islamabad and Rawalpindi. Agents list properties and manage leads, viewings and deals. An admin keeps the platform safe from fraud.

Built with **Flask**, **MySQL** and plain HTML, CSS and JavaScript.

---

## ✨ Features

### For clients
- Browse and search homes by city, purpose (buy or rent), type, bedrooms and price
- City-wise themes: pick a city on the Pakistan map and the whole site changes its look and shows only that city's homes
- Photo gallery on every property, with a quick-look popup on cards
- Save favourite homes with the heart button
- Send an inquiry to the agent, and report suspicious listings
- Password reset and email verification

### For agents
- Add, edit, hide and delete your own properties with up to 6 real photos each
- Lead pipeline: new inquiries, viewings and closed deals
- Upload a license for admin verification and earn the **Verified** badge

### For admins
- Block or unblock any account to stop fraud
- Hide or delete listings, handle reports, verify agent licenses
- Activity log of every admin action

### General
- Real numbers on the home page (properties, agents, deals)
- Pagination, loading screen, mobile friendly layout
- Security: CSRF protection, login rate limiting, safe session cookies, hashed reset tokens

---

## 🧰 Tech stack

| Part | Technology |
|------|-----------|
| Backend | Python, Flask |
| Database | MySQL (`mysql-connector-python`) |
| Frontend | Jinja templates, CSS, vanilla JS |
| Config | `python-dotenv` |

---

## 🚀 Run it on your computer

### 1. Requirements
- Python 3.10 or newer
- MySQL Server running locally

### 2. Get the code
```bash
git clone https://github.com/Abdul-Hadi-del/Maskan.git
cd Maskan
```

### 3. Create a virtual environment and install packages
```bash
python -m venv venv
venv\Scripts\activate          # Windows
# source venv/bin/activate     # Mac / Linux

pip install flask mysql-connector-python python-dotenv
```

### 4. Create the database
In MySQL:
```sql
CREATE DATABASE maskan_db;
```
Extra tables and columns are created automatically when the app starts.

### 5. Create the `.env` file
In the project folder, create a file named `.env`:
```
DB_HOST=localhost
DB_USER=root
DB_PASSWORD=your_mysql_password
DB_NAME=maskan_db

SECRET_KEY=put-a-long-random-string-here
MASKAN_DEBUG=1
```
Never upload this file to GitHub. It is already listed in `.gitignore`.

### 6. Start the site
```bash
python run.py
```
Open **http://127.0.0.1:5000**

---

## 👤 Useful scripts

| Command | What it does |
|---------|--------------|
| `python seed.py` | Adds a demo agent and 200 sample properties (50 per city) |
| `python make_admin.py` | Creates an admin account. Log in at `/admin/login` |

Demo agent after seeding: `demo.agent@maskan.pk` / `Demo@12345`

---

## ⚙️ Optional settings (`.env`)

| Variable | Purpose |
|----------|---------|
| `SECRET_KEY` | Keeps login sessions safe. Set it once and don't change it |
| `MASKAN_DEBUG` | `1` shows detailed errors. Use only on your own computer |
| `MASKAN_HTTPS` | `1` when the site runs on HTTPS |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` | Send real emails. If empty, emails (reset and verify links) are printed in the terminal |

---

## 📁 Project structure

```
Maskan/
├── run.py              # starts the server
├── seed.py             # demo data
├── make_admin.py       # create an admin
└── app/
    ├── routes.py       # all pages and actions
    ├── queries.py      # property search queries
    ├── auth.py         # login and registration
    ├── crm.py          # leads, viewings, deals
    ├── admin.py        # admin tools and database setup
    ├── accounts.py     # password reset, agent property editing
    ├── features.py     # photos, favourites, home stats
    ├── security.py     # CSRF and login rate limit
    ├── mailer.py       # email sending
    ├── images.py       # drawn property pictures
    ├── templates/      # HTML pages
    └── static/         # CSS, JavaScript, uploaded photos
```

---

## 🔐 Roles

| Role | Login page |
|------|-----------|
| Client | `/login` |
| Agent | `/login` (Agent tab) |
| Admin | `/admin/login` |

---

## 📌 Notes
- Uploaded photos are saved in `app/static/uploads/` and are not part of the repository.
- For a live website you need hosting plus an online MySQL database.

---

Made by **Abdul Hadi**
