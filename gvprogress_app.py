import os
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
import streamlit as st
from werkzeug.security import check_password_hash, generate_password_hash
from schema import initialize, PACKAGES
from ui import BUSINESS

ROOT = Path(__file__).resolve().parent
DB_PATH = os.getenv('DATABASE_PATH', str(ROOT / 'instance' / 'carwash.db'))
TIMES = [f'{hour:02}:00' for hour in range(8, 17)]

def get_now():
    try:
        return datetime.now(ZoneInfo('Africa/Johannesburg'))
    except Exception:
        return datetime.now()

def get_db():
    initialize(DB_PATH)
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA foreign_keys=ON')
    return conn

# Page config
st.set_page_config(
    page_title="GV Progress Car Wash",
    page_icon="🚗",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom Styling
st.markdown("""
<style>
    .main-title { font-size: 2.4rem; font-weight: 800; color: #0b2545; margin-bottom: 0.2rem; }
    .subtitle { font-size: 1.15rem; color: #4a5568; margin-bottom: 1.5rem; }
    .card { background-color: #ffffff; border: 1px solid #e2e8f0; border-radius: 10px; padding: 1.25rem; margin-bottom: 1rem; box-shadow: 0 4px 6px -1px rgba(0,0,0,0.05); }
    .card-title { font-size: 1.3rem; font-weight: 700; color: #0b2545; margin-bottom: 0.25rem; }
    .price-tag { font-size: 1.75rem; font-weight: 800; color: #1d6fd8; margin-bottom: 0.75rem; }
    .badge { display: inline-block; padding: 0.25rem 0.6rem; border-radius: 9999px; font-size: 0.8rem; font-weight: 600; text-transform: uppercase; }
    .badge-booked { background-color: #dbeafe; color: #1e40af; }
    .badge-completed { background-color: #dcfce7; color: #166534; }
    .badge-cancelled { background-color: #fee2e2; color: #991b1b; }
    .badge-no-show { background-color: #fef3c7; color: #92400e; }
</style>
""", unsafe_allow_html=True)

# Session state initialization
if 'logged_in_user' not in st.session_state:
    st.session_state.logged_in_user = None

# Sidebar navigation
st.sidebar.title("GV Progress Car Wash")
st.sidebar.caption("Saselamani, Limpopo · Professional Car Care")

# Auto-seed admin/staff if empty
def ensure_default_accounts():
    with closing(get_db()) as db:
        admin = db.execute("SELECT 1 FROM users WHERE role IN ('owner', 'staff')").fetchone()
        if not admin:
            db.execute("INSERT OR IGNORE INTO users(name,email,password_hash,role) VALUES(?,?,?,?)",
                       ('Owner', 'owner@gvprogresscarwash.co.za', generate_password_hash('OwnerPass123!'), 'owner'))
            db.execute("INSERT OR IGNORE INTO users(name,email,password_hash,role) VALUES(?,?,?,?)",
                       ('Staff', 'staff@gvprogresscarwash.co.za', generate_password_hash('StaffPass123!'), 'staff'))
            db.commit()

ensure_default_accounts()

menu_options = ["🏠 Home & Services", "📅 Book a Wash", "📋 My Bookings", "🔐 Staff & Owner Dashboard", "ℹ️ About & Contact"]
choice = st.sidebar.radio("Navigate", menu_options)

if st.session_state.logged_in_user:
    u = st.session_state.logged_in_user
    st.sidebar.divider()
    st.sidebar.markdown(f"**Logged in as:** {u['name']} ({u['role'].title()})")
    if st.sidebar.button("Log out"):
        st.session_state.logged_in_user = None
        st.rerun()

# Helper queries
def fetch_services(active_only=True):
    with closing(get_db()) as db:
        if active_only:
            return db.execute("SELECT * FROM services WHERE active=1 ORDER BY id").fetchall()
        return db.execute("SELECT * FROM services ORDER BY id").fetchall()

def is_slot_available(day_str, time_str, keep_booking_id=None):
    today = get_now().date()
    current_hour = get_now().hour
    try:
        booking_date = datetime.strptime(day_str, '%Y-%m-%d').date()
    except Exception:
        return False, "Invalid date format."

    if not (today <= booking_date <= today + timedelta(days=30)):
        return False, "Date must be within the next 30 days."

    if booking_date == today and int(time_str[:2]) <= current_hour:
        return False, "Time has already passed."

    with closing(get_db()) as db:
        blocked = db.execute("SELECT 1 FROM blocked_slots WHERE day=? AND time=?", (day_str, time_str)).fetchone()
        if blocked:
            return False, "Slot blocked by management."

        query = "SELECT 1 FROM bookings WHERE day=? AND time=? AND status='booked'"
        params = [day_str, time_str]
        if keep_booking_id:
            query += " AND id!=?"
            params.append(keep_booking_id)

        booked = db.execute(query, params).fetchone()
        if booked:
            return False, "Slot already booked."

    return True, "Available"

# ==================== PAGE: HOME & SERVICES ====================
if choice == "🏠 Home & Services":
    st.markdown("<div class='main-title'>GV Progress Car Wash</div>", unsafe_allow_html=True)
    st.markdown("<div class='subtitle'>Shine like new. Professional car care on the R524 Punda Maria Road in Saselamani.</div>", unsafe_allow_html=True)

    st.subheader("Wash Packages")
    services = fetch_services(active_only=True)
    cols = st.columns(len(services) if services else 1)
    for idx, s in enumerate(services):
        with cols[idx]:
            st.markdown(f"""
            <div class='card'>
                <div class='card-title'>{s['name']}</div>
                <div class='price-tag'>R{s['price']}</div>
            </div>
            """, unsafe_allow_html=True)
            items = s['items'].split('|')
            for it in items:
                st.markdown(f"✓ {it}")
            st.write("")
            if st.button(f"Book {s['name']}", key=f"btn_s_{s['id']}"):
                st.session_state['preselected_service'] = s['id']
                st.info("Head to the '📅 Book a Wash' tab in the left sidebar to complete your booking!")

    st.divider()
    st.subheader("Business Hours")
    for day_label, hrs in BUSINESS['hours']:
        st.write(f"**{day_label}:** {hrs}")

# ==================== PAGE: BOOK A WASH ====================
elif choice == "📅 Book a Wash":
    st.markdown("<div class='main-title'>Book Your Wash</div>", unsafe_allow_html=True)
    st.markdown("<div class='subtitle'>Reserve your slot in advance. No queues, prompt professional service.</div>", unsafe_allow_html=True)

    today = get_now().date()
    max_day = today + timedelta(days=30)

    selected_date = st.date_input("Select Date", value=today, min_value=today, max_value=max_day)
    date_str = selected_date.isoformat()

    services = fetch_services(active_only=True)
    service_names = {s['id']: f"{s['name']} — R{s['price']}" for s in services}
    default_s_idx = 0
    if 'preselected_service' in st.session_state and st.session_state['preselected_service'] in service_names:
        default_s_idx = list(service_names.keys()).index(st.session_state['preselected_service'])

    service_id = st.selectbox("Choose Service", options=list(service_names.keys()), format_func=lambda x: service_names[x], index=default_s_idx)

    st.subheader(f"Available Slots for {date_str}")
    slot_availability = {}
    for t in TIMES:
        avail, reason = is_slot_available(date_str, t)
        slot_availability[t] = (avail, reason)

    available_times = [t for t, (avail, _) in slot_availability.items() if avail]

    if not available_times:
        st.warning(f"No available slots left for {date_str}. Please pick another date.")
    else:
        chosen_time = st.radio("Choose Slot Time", options=available_times, horizontal=True)

        st.subheader("Your Contact Information")
        default_name = st.session_state.logged_in_user['name'] if st.session_state.logged_in_user else ""
        default_email = st.session_state.logged_in_user['email'] if st.session_state.logged_in_user else ""
        default_phone = st.session_state.logged_in_user['phone'] if st.session_state.logged_in_user and 'phone' in st.session_state.logged_in_user.keys() else ""

        col1, col2 = st.columns(2)
        with col1:
            name = st.text_input("Full Name", value=default_name)
            phone = st.text_input("Phone Number (WhatsApp preferred)", value=default_phone)
        with col2:
            email = st.text_input("Email Address", value=default_email)

        if st.button("Confirm Booking", type="primary"):
            if not name.strip() or not email.strip() or "@" not in email:
                st.error("Please enter a valid name and email address.")
            else:
                with closing(get_db()) as db:
                    # Find or create user
                    user = db.execute("SELECT * FROM users WHERE email=?", (email.strip().lower(),)).fetchone()
                    if not user:
                        default_hash = generate_password_hash("CarwashGuest2026!")
                        cur = db.execute("INSERT INTO users(name,phone,email,password_hash) VALUES(?,?,?,?)",
                                         (name.strip(), phone.strip(), email.strip().lower(), default_hash))
                        user_id = cur.lastrowid
                    else:
                        user_id = user['id']

                    # Re-verify slot availability
                    avail, reason = is_slot_available(date_str, chosen_time)
                    if not avail:
                        st.error(f"Slot {chosen_time} is no longer available: {reason}")
                    else:
                        try:
                            db.execute("INSERT INTO bookings(user_id,service_id,day,time,status) VALUES(?,?,?,?,'booked')",
                                       (user_id, service_id, date_str, chosen_time))
                            db.commit()
                            st.success(f"🎉 Booking Confirmed for {name}! Date: {date_str} at {chosen_time}.")
                            st.balloons()
                        except sqlite3.IntegrityError:
                            st.error("This slot was just booked by another customer. Please select another time.")

# ==================== PAGE: MY BOOKINGS ====================
elif choice == "📋 My Bookings":
    st.markdown("<div class='main-title'>My Bookings</div>", unsafe_allow_html=True)
    lookup_email = st.session_state.logged_in_user['email'] if st.session_state.logged_in_user else st.text_input("Enter your registered email to view bookings:")

    if lookup_email:
        with closing(get_db()) as db:
            user = db.execute("SELECT * FROM users WHERE email=?", (lookup_email.strip().lower(),)).fetchone()
            if not user:
                st.info("No bookings found under this email.")
            else:
                bookings = db.execute("""
                    SELECT b.*, s.name as service_name, s.price
                    FROM bookings b
                    JOIN services s ON s.id = b.service_id
                    WHERE b.user_id = ?
                    ORDER BY b.day DESC, b.time DESC
                """, (user['id'],)).fetchall()

                if not bookings:
                    st.info("No bookings recorded yet.")
                else:
                    for b in bookings:
                        status_class = f"badge-{b['status']}"
                        with st.container():
                            st.markdown(f"""
                            <div class='card'>
                                <div style='display:flex; justify-content:space-between; align-items:center;'>
                                    <div class='card-title'>{b['service_name']} — R{b['price']}</div>
                                    <span class='badge {status_class}'>{b['status']}</span>
                                </div>
                                <p style='color:#4a5568; margin-top:0.4rem;'>📅 <b>{b['day']}</b> at 🕒 <b>{b['time']}</b></p>
                            </div>
                            """, unsafe_allow_html=True)

                            if b['status'] == 'booked':
                                c1, c2 = st.columns([1, 4])
                                with c1:
                                    if st.button("Cancel", key=f"cancel_{b['id']}"):
                                        with closing(get_db()) as update_db:
                                            update_db.execute("UPDATE bookings SET status='cancelled' WHERE id=?", (b['id'],))
                                            update_db.commit()
                                        st.success("Booking cancelled.")
                                        st.rerun()
                                with c2:
                                    with st.expander("Reschedule"):
                                        new_date = st.date_input("New Date", value=get_now().date(), key=f"r_date_{b['id']}")
                                        new_date_str = new_date.isoformat()
                                        avail_resched = [t for t in TIMES if is_slot_available(new_date_str, t, keep_booking_id=b['id'])[0]]
                                        if avail_resched:
                                            new_time = st.selectbox("New Time", options=avail_resched, key=f"r_time_{b['id']}")
                                            if st.button("Save New Slot", key=f"save_r_{b['id']}"):
                                                with closing(get_db()) as update_db:
                                                    update_db.execute("UPDATE bookings SET day=?, time=? WHERE id=?", (new_date_str, new_time, b['id']))
                                                    update_db.commit()
                                                st.success("Booking rescheduled!")
                                                st.rerun()
                                        else:
                                            st.warning("No open slots on selected date.")

# ==================== PAGE: STAFF & OWNER DASHBOARD ====================
elif choice == "🔐 Staff & Owner Dashboard":
    st.markdown("<div class='main-title'>Staff & Owner Management</div>", unsafe_allow_html=True)

    if not st.session_state.logged_in_user or st.session_state.logged_in_user['role'] not in ('staff', 'owner'):
        st.subheader("Login Required")
        st.write("Please sign in with your staff or owner credentials.")
        with st.form("staff_login"):
            login_email = st.text_input("Email", value="owner@gvprogresscarwash.co.za")
            login_pw = st.text_input("Password", type="password")
            submit = st.form_submit_button("Sign In")
            if submit:
                with closing(get_db()) as db:
                    u = db.execute("SELECT * FROM users WHERE email=?", (login_email.strip().lower(),)).fetchone()
                    if u and check_password_hash(u['password_hash'], login_pw):
                        if u['role'] in ('staff', 'owner'):
                            st.session_state.logged_in_user = u
                            st.success(f"Welcome back, {u['name']}!")
                            st.rerun()
                        else:
                            st.error("Customer accounts do not have staff dashboard access.")
                    else:
                        st.error("Invalid email or password.")
    else:
        current_user = st.session_state.logged_in_user
        st.info(f"Viewing as **{current_user['role'].title()}** ({current_user['email']})")

        # Owner 30-day stats
        if current_user['role'] == 'owner':
            st.subheader("Last 30 Days Overview")
            since_date = (get_now().date() - timedelta(days=29)).isoformat()
            end_date = get_now().date().isoformat()
            with closing(get_db()) as db:
                summary = db.execute("""
                    SELECT b.status, s.price
                    FROM bookings b
                    JOIN services s ON s.id = b.service_id
                    WHERE b.day BETWEEN ? AND ?
                """, (since_date, end_date)).fetchall()

            total_bookings = len(summary)
            completed_bookings = sum(1 for b in summary if b['status'] == 'completed')
            revenue = sum(b['price'] for b in summary if b['status'] == 'completed')
            no_shows = sum(1 for b in summary if b['status'] == 'no-show')
            cancelled = sum(1 for b in summary if b['status'] == 'cancelled')

            m1, m2, m3, m4, m5 = st.columns(5)
            m1.metric("Total Bookings", total_bookings)
            m2.metric("Completed", completed_bookings)
            m3.metric("Revenue", f"R{revenue}")
            m4.metric("No-Shows", no_shows)
            m5.metric("Cancelled", cancelled)
            st.divider()

        # Day view
        st.subheader("Daily Bookings Schedule")
        dash_date = st.date_input("View Date", value=get_now().date(), key="dash_date")
        dash_date_str = dash_date.isoformat()

        with closing(get_db()) as db:
            bookings = db.execute("""
                SELECT b.*, u.name as customer, u.phone, s.name as service_name, s.price
                FROM bookings b
                JOIN users u ON u.id = b.user_id
                JOIN services s ON s.id = b.service_id
                WHERE b.day = ?
                ORDER BY b.time
            """, (dash_date_str,)).fetchall()

        if not bookings:
            st.write(f"No bookings scheduled for {dash_date_str}.")
        else:
            for b in bookings:
                col1, col2, col3, col4 = st.columns([1, 2, 2, 2])
                with col1:
                    st.write(f"⏰ **{b['time']}**")
                with col2:
                    st.write(f"👤 **{b['customer']}**\n📞 {b['phone']}")
                with col3:
                    st.write(f"🧼 {b['service_name']} (R{b['price']})\nStatus: `{b['status']}`")
                with col4:
                    if b['status'] == 'booked':
                        if st.button("Mark Completed", key=f"comp_{b['id']}"):
                            with closing(get_db()) as udb:
                                udb.execute("UPDATE bookings SET status='completed' WHERE id=?", (b['id'],))
                                udb.commit()
                            st.rerun()
                        if st.button("Mark No-Show", key=f"noshow_{b['id']}"):
                            with closing(get_db()) as udb:
                                udb.execute("UPDATE bookings SET status='no-show' WHERE id=?", (b['id'],))
                                udb.commit()
                            st.rerun()
                st.divider()

        # Block / Unblock slots
        st.subheader(f"Block Slots on {dash_date_str}")
        with st.form("block_slot_form"):
            block_time = st.selectbox("Select Hour to Block", options=TIMES)
            reason = st.text_input("Reason (e.g. Maintenance, Heavy Rain, Staff shortage)")
            if st.form_submit_button("Block Slot"):
                with closing(get_db()) as db:
                    try:
                        db.execute("INSERT INTO blocked_slots(day, time, reason) VALUES(?,?,?)",
                                   (dash_date_str, block_time, reason.strip()[:200]))
                        db.commit()
                        st.success(f"Slot {block_time} on {dash_date_str} blocked.")
                        st.rerun()
                    except sqlite3.IntegrityError:
                        st.warning("Slot is already blocked.")

        with closing(get_db()) as db:
            blocked_list = db.execute("SELECT * FROM blocked_slots WHERE day=? ORDER BY time", (dash_date_str,)).fetchall()
        if blocked_list:
            st.write("**Currently Blocked Slots:**")
            for blk in blocked_list:
                c1, c2 = st.columns([3, 1])
                c1.write(f"🚫 {blk['time']} — {blk['reason'] or 'No reason given'}")
                if c2.button("Unblock", key=f"unblk_{blk['id']}"):
                    with closing(get_db()) as db:
                        db.execute("DELETE FROM blocked_slots WHERE id=?", (blk['id'],))
                        db.commit()
                    st.rerun()

        # Service and Price Management (Owner Only)
        if current_user['role'] == 'owner':
            st.divider()
            st.subheader("Manage Services & Pricing")
            all_s = fetch_services(active_only=False)
            for s in all_s:
                with st.expander(f"{s['name']} — R{s['price']} ({'Active' if s['active'] else 'Inactive'})"):
                    with st.form(f"svc_form_{s['id']}"):
                        new_price = st.number_input("Price (ZAR)", value=int(s['price']), min_value=1)
                        toggle_active = st.checkbox("Active / Available for booking", value=bool(s['active']))
                        if st.form_submit_button("Save Changes"):
                            with closing(get_db()) as db:
                                db.execute("UPDATE services SET price=?, active=? WHERE id=?",
                                           (int(new_price), 1 if toggle_active else 0, s['id']))
                                db.commit()
                            st.success(f"Updated {s['name']}!")
                            st.rerun()

# ==================== PAGE: ABOUT & CONTACT ====================
elif choice == "ℹ️ About & Contact":
    st.markdown("<div class='main-title'>Contact & Location</div>", unsafe_allow_html=True)
    st.write(f"**Address:** {BUSINESS['address']}")
    st.write(f"**Phone:** {BUSINESS['phone']}")
    st.write(f"**Email:** {BUSINESS['email']}")
    st.write(f"**WhatsApp:** {BUSINESS['whatsapp']}")
    st.markdown(f"[Chat on WhatsApp](https://wa.me/27824567890)")
    st.info("Find us on the R524 Punda Maria Road at GV Baloyi Center, Saselamani. Secure parking available on premises.")
