#!/usr/bin/env python3
"""Seed the Mokoena Logistics database with realistic, fictional data.

Generates customers (South African names, Gauteng addresses, phone numbers and
valid-format ID numbers), portal logins, shipments with tracking history, and
monthly invoices for business accounts.

Everything is fictional. ID numbers pass the SA checksum but belong to nobody.

Usage (reads DB_HOST, DB_PORT, DB_NAME and the admin credentials from the environment):

    export DB_NAME=mokoena DB_ADMIN_USER=root DB_ADMIN_PASSWORD=...
    python3 seed.py                      # 500 customers, seed 2026
    python3 seed.py --customers 800
    python3 seed.py --seed 41007         # different data per student
    python3 seed.py --reset              # wipe existing rows first

Run it with an admin account, not the app's user: --reset needs DELETE,
which the app user deliberately doesn't have.

Requirements: pip install -r requirements-seed.txt
"""
import argparse
import os
import random
import sys
from datetime import date, datetime, timedelta
from decimal import Decimal

try:
    import bcrypt
    import pymysql
    from faker import Faker
except ImportError as exc:
    sys.exit(f"Missing dependency ({exc.name}). Run: pip install -r requirements-seed.txt")

DEMO_PASSWORD = "Mokoena-Demo-2026"

# Suburb, city/area, postal code
PLACES = [
    ("Bedfordview", "Germiston", "2007"), ("Primrose", "Germiston", "1401"), ("Elsburg", "Germiston", "1407"),
    ("Rynfield", "Benoni", "1501"), ("Northmead", "Benoni", "1501"), ("Boksburg North", "Boksburg", "1459"),
    ("Kempton Park", "Ekurhuleni", "1619"), ("Edenvale", "Ekurhuleni", "1610"), ("Brakpan", "Ekurhuleni", "1541"),
    ("New Redruth", "Alberton", "1449"), ("Meyersdal", "Alberton", "1448"), ("Springs", "Ekurhuleni", "1559"),
    ("Sandton", "Johannesburg", "2196"), ("Rosebank", "Johannesburg", "2196"), ("Melville", "Johannesburg", "2092"),
    ("Midrand", "Johannesburg", "1685"), ("Fourways", "Johannesburg", "2191"), ("Randburg", "Johannesburg", "2194"),
    ("Braamfontein", "Johannesburg", "2001"), ("Maboneng", "Johannesburg", "2094"), ("Alexandra", "Johannesburg", "2090"),
    ("Orlando", "Soweto", "1804"), ("Diepkloof", "Soweto", "1864"), ("Protea Glen", "Soweto", "1819"),
    ("Hatfield", "Pretoria", "0083"), ("Centurion", "Pretoria", "0157"), ("Arcadia", "Pretoria", "0083"),
    ("Mamelodi", "Pretoria", "0122"), ("Montana", "Pretoria", "0182"), ("Soshanguve", "Pretoria", "0152"),
    ("Roodepoort", "West Rand", "1724"), ("Krugersdorp", "West Rand", "1739"), ("Randfontein", "West Rand", "1759"),
    ("Tembisa", "Ekurhuleni", "1632"), ("Vosloorus", "Ekurhuleni", "1475"), ("Katlehong", "Ekurhuleni", "1431"),
]
STREETS = ["Church", "Main", "Market", "Station", "Jacaranda", "Protea", "Voortrekker", "Long", "Oak", "Pine",
           "Mandela", "Sisulu", "Tambo", "Biko", "Rissik", "Commissioner", "Pritchard", "Jan Smuts", "Beyers Naude",
           "Rivonia", "Louis Botha", "Paul Kruger", "Pretorius", "Thabo", "Lilian Ngoyi", "Albertina"]
STREET_TYPES = ["Street", "Road", "Avenue", "Drive", "Crescent", "Lane"]

FIRST_NAMES = ["Thandi", "Sipho", "Lerato", "Kagiso", "Naledi", "Pieter", "Ayesha", "Bongani", "Zanele", "Johan",
               "Refilwe", "Mpho", "Nomsa", "Tumelo", "Fatima", "David", "Karabo", "Lindiwe", "Thabo", "Precious",
               "Anele", "Busisiwe", "Kamogelo", "Palesa", "Tshepo", "Dineo", "Ruan", "Annelie", "Priya", "Yusuf",
               "Sarah", "Michael", "Nthabiseng", "Lwazi", "Khanyisile", "Mandla", "Keabetswe", "Ofentse", "Neo", "Rethabile"]
LAST_NAMES = ["Mokoena", "Khumalo", "Dube", "Nkosi", "van der Merwe", "Naidoo", "Molefe", "Botha", "Mahlangu",
              "Pillay", "Sithole", "Ndlovu", "Mabaso", "Mthembu", "Radebe", "Modise", "Masilela", "Pretorius",
              "Venter", "Govender", "Moodley", "Mokwena", "Tshabalala", "Zwane", "Maseko", "Baloyi", "Shabalala",
              "Smith", "Williams", "Jacobs", "Petersen", "Hendricks", "Matlala", "Letsoalo", "Mathebula", "Chauke"]
BUSINESS_WORDS = ["Crafts", "Trading", "Supplies", "Boutique", "Pharmacy", "Hardware", "Bakery", "Electronics",
                  "Printers", "Textiles", "Auto Spares", "Furniture", "Wellness", "Books", "Designs", "Imports"]

FLOW = ["booked", "collected", "at_depot", "in_transit", "out_for_delivery", "delivered"]
PRICE = {("documents", "same-day"): 120, ("documents", "next-day"): 85,
         ("parcel", "same-day"): 140, ("parcel", "next-day"): 95}
BUSINESS_RATE = Decimal("0.70")


class Gen:
    def __init__(self, seed: int, now: datetime):
        self.r = random.Random(seed)
        self.fake = Faker("zu_ZA")
        self.fake.seed_instance(seed)
        self.now = now

    # ----- people -----
    def first_name(self):
        return self.fake.first_name() if self.r.random() < 0.35 else self.r.choice(FIRST_NAMES)

    def last_name(self):
        return self.fake.last_name() if self.r.random() < 0.35 else self.r.choice(LAST_NAMES)

    def phone(self):
        return f"0{self.r.choice('678')}{self.r.randint(0, 9)} {self.r.randint(100, 999)} {self.r.randint(1000, 9999)}"

    def id_number(self) -> str:
        """13-digit SA ID: YYMMDD SSSS C A Z, where Z is a Luhn check digit."""
        born = date(1955, 1, 1) + timedelta(days=self.r.randint(0, 365 * 50))
        gender = self.r.randint(0, 9999)
        body = f"{born:%y%m%d}{gender:04d}08"
        digits = [int(d) for d in body]
        total = 0
        for i, d in enumerate(reversed(digits)):
            if i % 2 == 0:
                d *= 2
                if d > 9:
                    d -= 9
            total += d
        return body + str((10 - total % 10) % 10)

    def address(self):
        suburb, city, code = self.r.choice(PLACES)
        line = f"{self.r.randint(1, 450)} {self.r.choice(STREETS)} {self.r.choice(STREET_TYPES)}"
        return line, suburb, city, code


def connect():
    try:
        return pymysql.connect(
            host=os.environ.get("DB_HOST", "127.0.0.1"),
            port=int(os.environ.get("DB_PORT", "3306")),
            user=os.environ["DB_ADMIN_USER"],
            password=os.environ["DB_ADMIN_PASSWORD"],
            database=os.environ["DB_NAME"],
            charset="utf8mb4",
            autocommit=False,
        )
    except KeyError as exc:
        sys.exit(f"Set {exc.args[0]} (and DB_NAME, DB_ADMIN_USER, DB_ADMIN_PASSWORD).")


def reset(cur):
    for table in ["tracking_events", "invoices", "shipments", "portal_users", "customers", "contact_messages"]:
        cur.execute(f"DELETE FROM {table}")          # fixed table names, not user input
        cur.execute(f"ALTER TABLE {table} AUTO_INCREMENT = 1")


def build(g: Gen, n_customers: int):
    customers, users, shipments, events, invoices = [], [], [], [], []
    demo_hash = bcrypt.hashpw(DEMO_PASSWORD.encode(), bcrypt.gensalt(rounds=12)).decode()

    # --- Fixed demo accounts (ids 1 and 2), used in the README and dev docs ---
    fixed = [
        ("Lerato", "Dube", "Dube Crafts", "lerato@dubecrafts.example", 1, ("1 Station Road", "Bedfordview", "Germiston", "2007")),
        ("Sipho", "Khumalo", None, "sipho.khumalo@example.com", 0, ("27 Vilakazi Street", "Orlando", "Soweto", "1804")),
    ]
    for i, (fn, ln, comp, email, biz, addr) in enumerate(fixed, start=1):
        customers.append([i, f"MK-{100000 + i}", fn, ln, comp, email, g.phone(), g.id_number(), *addr, biz,
                          g.now - timedelta(days=g.r.randint(400, 900))])
        users.append((i, email, demo_hash))

    # --- Generated customers ---
    used_emails = {c[5] for c in customers}
    for i in range(len(fixed) + 1, n_customers + 1):
        fn, ln = g.first_name(), g.last_name()
        is_biz = 1 if g.r.random() < 0.12 else 0
        company = f"{ln} {g.r.choice(BUSINESS_WORDS)}" if is_biz else None
        domain = (company.lower().replace(" ", "") + ".example") if is_biz else g.r.choice(["example.com", "example.net", "example.org"])
        local = f"{fn}.{ln}".lower().replace(" ", "").replace("'", "")
        email = f"{local}@{domain}"
        while email in used_emails:
            email = f"{local}{g.r.randint(2, 999)}@{domain}"
        used_emails.add(email)
        line, suburb, city, code = g.address()
        customers.append([i, f"MK-{100000 + i}", fn, ln, company, email, g.phone(), g.id_number(),
                          line, suburb, city, code, is_biz, g.now - timedelta(days=g.r.randint(10, 1200))])
        # All business accounts and ~30% of personal customers use the portal.
        # Their passwords are random and never printed: only the demo accounts can log in.
        if is_biz or g.r.random() < 0.30:
            pw = bcrypt.hashpw(os.urandom(18).hex().encode(), bcrypt.gensalt(rounds=4)).decode()
            users.append((i, email, pw))

    by_id = {c[0]: c for c in customers}

    # --- Shipments ---
    next_code = 238000

    def add_shipment(code, cust, service, speed, created, status=None, dest=None):
        sid = len(shipments) + 1
        is_biz = cust[12]
        o_sub, o_city = cust[9], cust[10]
        line, d_sub, d_city, _ = dest or g.address()
        weight = Decimal("0.5") if service == "documents" else Decimal(str(round(g.r.uniform(0.5, 28), 1)))
        if service == "pallet":
            weight = Decimal(g.r.randint(150, 950))
        price = Decimal(1450 + int(weight) * 2) if service == "pallet" else Decimal(PRICE[(service, speed)])
        if is_biz and service != "pallet":
            price = (price * BUSINESS_RATE).quantize(Decimal("1"))
        hours = {"same-day": 6, "next-day": 30, "scheduled": 54}[speed]
        eta = created + timedelta(hours=hours)
        age_h = (g.now - created).total_seconds() / 3600
        if status is None:
            if age_h > hours + 24:
                status = "delivered" if g.r.random() > 0.05 else g.r.choice(["failed", "returned"])
            else:
                progress = max(0.0, min(age_h / hours, 1.0))
                status = FLOW[min(int(progress * (len(FLOW) - 1)), len(FLOW) - 2)]
        recipient = f"{g.first_name()} {g.last_name()}"
        shipments.append((sid, code, cust[0], service, speed, status, o_sub, o_city, recipient, g.phone(),
                           line, d_sub, d_city, weight, price, eta, created))

        # Tracking events up to the current status
        stop = len(FLOW) if status in ("delivered", "failed", "returned") else FLOW.index(status) + 1
        if status in ("failed", "returned"):
            stop = FLOW.index("out_for_delivery") + 1
        t = created
        step = timedelta(hours=max(hours / len(FLOW), 1))
        for st in FLOW[:stop]:
            loc = {"booked": o_sub, "collected": o_sub, "at_depot": "Germiston depot", "in_transit": "Germiston depot",
                   "out_for_delivery": d_sub, "delivered": d_sub}[st]
            note = "Signed for at door" if st == "delivered" else ("Bay " + str(g.r.randint(1, 12)) if st == "at_depot" else None)
            if t > g.now:
                break
            events.append((sid, st, loc, note, t))
            t += step + timedelta(minutes=g.r.randint(0, 90))
        if status == "failed":
            events.append((sid, "failed", d_sub, "Nobody home, card left", min(t, g.now)))
        if status == "returned":
            events.append((sid, "failed", d_sub, "Nobody home, card left", min(t, g.now)))
            events.append((sid, "returned", "Germiston depot", "Returned after two attempts", min(t + timedelta(days=2), g.now)))

    # The three tracking codes used on track.html
    add_shipment("MKL-240117", by_id[1], "parcel", "next-day", g.now - timedelta(hours=20), "out_for_delivery",
                 ("14 Kingfisher Street", "Rynfield", "Benoni", "1501"))
    add_shipment("MKL-240098", by_id[2], "documents", "same-day", g.now - timedelta(days=2), "delivered",
                 ("9 Park Street", "Hatfield", "Pretoria", "0083"))
    add_shipment("MKL-239954", by_id[3], "pallet", "scheduled", g.now - timedelta(hours=26), "at_depot",
                 ("221 Klipspruit Road", "Orlando", "Soweto", "1804"))
    fixed_codes = {"MKL-240117", "MKL-240098", "MKL-239954"}

    for cust in customers:
        n = g.r.randint(10, 40) if cust[12] else g.r.choices([0, 1, 2, 3, 5, 8], weights=[15, 30, 25, 15, 10, 5])[0]
        if cust[0] == 1:
            n = 30
        span = max(min((g.now - cust[13]).days, 180), 1)
        for _ in range(n):
            next_code += g.r.randint(1, 9)
            code = f"MKL-{next_code}"
            if code in fixed_codes:
                continue
            # Skewed towards recent days, so the portal always has shipments in progress.
            days_ago = int(span * g.r.random() ** 2.2)
            created = g.now - timedelta(days=days_ago, hours=g.r.randint(0, 12), minutes=g.r.randint(0, 59))
            service = "pallet" if cust[12] and g.r.random() < 0.08 else g.r.choice(["parcel", "parcel", "parcel", "documents"])
            speed = "scheduled" if service == "pallet" else g.r.choice(["next-day", "next-day", "next-day", "same-day"])
            add_shipment(code, cust, service, speed, created)

    # --- Monthly invoices for business accounts (last 6 months) ---
    month_start = date(g.now.year, g.now.month, 1)
    for cust in customers:
        if not cust[12]:
            continue
        for back in range(1, 7):
            y, m = month_start.year, month_start.month - back
            while m <= 0:
                y, m = y - 1, m + 12
            period = f"{y}-{m:02d}"
            nxt = date(y + (m == 12), m % 12 + 1, 1)
            issued = nxt - timedelta(days=1)
            amount = sum(s[14] for s in shipments if s[2] == cust[0] and s[16].strftime("%Y-%m") == period)
            if amount == 0:
                amount = Decimal(g.r.randint(800, 4500))
            status = "paid" if back > 1 else g.r.choice(["unpaid", "unpaid", "paid"])
            if back == 2 and g.r.random() < 0.1:
                status = "overdue"
            invoices.append((f"INV-{y}-{m:02d}{cust[0]:04d}", cust[0], period, amount, status, issued))

    return customers, users, shipments, events, invoices


def insert(cur, customers, users, shipments, events, invoices):
    cur.executemany(
        """INSERT INTO customers (id, account_no, first_name, last_name, company, email, phone, id_number,
               address_line, suburb, city, postal_code, is_business, created_at)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""", customers)
    cur.executemany("INSERT INTO portal_users (customer_id, email, password_hash) VALUES (%s,%s,%s)", users)
    cur.executemany(
        """INSERT INTO shipments (id, tracking_code, customer_id, service, speed, status, origin_suburb, origin_city,
               recipient_name, recipient_phone, dest_address, dest_suburb, dest_city, weight_kg, price_zar, eta, created_at)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""", shipments)
    for i in range(0, len(events), 2000):
        cur.executemany("INSERT INTO tracking_events (shipment_id, status, location, note, created_at) VALUES (%s,%s,%s,%s,%s)",
                        events[i:i + 2000])
    cur.executemany("INSERT INTO invoices (invoice_no, customer_id, period, amount_zar, status, issued_at) VALUES (%s,%s,%s,%s,%s,%s)",
                    invoices)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--customers", type=int, default=500, help="number of customers (default 500, minimum 3)")
    ap.add_argument("--seed", type=int, default=2026, help="random seed; use a different one per student")
    ap.add_argument("--reset", action="store_true", help="delete all existing rows first")
    args = ap.parse_args()
    if args.customers < 3:
        ap.error("--customers must be at least 3")

    now = datetime.now().replace(second=0, microsecond=0)
    data = build(Gen(args.seed, now), args.customers)

    db = connect()
    try:
        with db.cursor() as cur:
            if args.reset:
                reset(cur)
            else:
                cur.execute("SELECT COUNT(*) FROM customers")
                if cur.fetchone()[0]:
                    sys.exit("The database already has customers. Use --reset to replace them.")
            insert(cur, *data)
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

    c, u, s, e, i = (len(x) for x in data)
    print(f"Seeded {c} customers, {u} portal users, {s} shipments, {e} tracking events, {i} invoices (seed {args.seed}).")
    print(f"Demo logins (password {DEMO_PASSWORD}):")
    print("  lerato@dubecrafts.example   business account")
    print("  sipho.khumalo@example.com   personal account")


if __name__ == "__main__":
    main()
