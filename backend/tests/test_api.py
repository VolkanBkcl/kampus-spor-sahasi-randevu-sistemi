import threading
from datetime import timedelta

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.database import engine
from app.services import now_local

from .conftest import login


def today():
    return now_local().date()


def next_monday(weeks_ahead=1):
    t = today()
    return t + timedelta(days=(7 - t.weekday()) + 7 * (weeks_ahead - 1))


def new_student(client, n, email=None):
    email = email or f"ogrenci{n}@firat.edu.tr"
    r = client.post("/api/auth/register", json={
        "full_name": f"Test Öğrenci {n}", "student_number": f"2300000{n:02d}",
        "email": email, "password": "Sifre1234", "kvkk_accepted": True,
    })
    assert r.status_code == 201, r.text
    code = r.json()["verification_code"]
    r = client.post("/api/auth/verify", json={"email": email, "code": code})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def book(client, headers, field_id, d, hour, note=None):
    return client.post("/api/reservations", headers=headers, json={
        "field_id": field_id, "date": str(d), "start_time": f"{hour:02d}:00", "note": note,
    })


# ---------------- Kayıt / giriş ----------------
def test_register_requires_firat_domain(client):
    r = client.post("/api/auth/register", json={
        "full_name": "Dış Kullanıcı", "student_number": "999999", "email": "a@gmail.com",
        "password": "Sifre1234", "kvkk_accepted": True,
    })
    assert r.status_code == 422
    assert "firat.edu.tr" in r.json()["detail"]


def test_register_requires_kvkk(client):
    r = client.post("/api/auth/register", json={
        "full_name": "Kvkk Yok", "student_number": "888888", "email": "kvkk@firat.edu.tr",
        "password": "Sifre1234", "kvkk_accepted": False,
    })
    assert r.status_code == 422
    assert "KVKK" in r.json()["detail"]


def test_register_verify_login_flow(client):
    email = "akis.testi@firat.edu.tr"
    r = client.post("/api/auth/register", json={
        "full_name": "Akış Testi", "student_number": "230000099", "email": email.upper(),
        "password": "Sifre1234", "kvkk_accepted": True,
    })
    assert r.status_code == 201
    code = r.json()["verification_code"]
    assert client.post("/api/auth/login", json={"email": email, "password": "Sifre1234"}).status_code == 403
    wrong = "000000" if code != "000000" else "111111"
    r = client.post("/api/auth/verify", json={"email": email, "code": wrong})
    assert r.status_code == 400 and "Kalan deneme" in r.json()["detail"]
    assert client.post("/api/auth/verify", json={"email": email, "code": code}).status_code == 200
    h = login(client, email, "Sifre1234")
    me = client.get("/api/auth/me", headers=h).json()
    assert me["role"] == "student" and me["email"] == email


def test_verification_code_locks_after_max_attempts(client):
    email = "kaba.kuvvet@firat.edu.tr"
    r = client.post("/api/auth/register", json={
        "full_name": "Kaba Kuvvet", "student_number": "230000098", "email": email,
        "password": "Sifre1234", "kvkk_accepted": True,
    })
    code = r.json()["verification_code"]
    wrong = "000000" if code != "000000" else "111111"
    for _ in range(5):
        client.post("/api/auth/verify", json={"email": email, "code": wrong})
    # Doğru kod bile artık işe yaramaz
    r = client.post("/api/auth/verify", json={"email": email, "code": code})
    assert r.status_code == 400


def test_login_rate_limit(client):
    for _ in range(10):
        r = client.post("/api/auth/login", json={"email": "sks@firat.edu.tr", "password": "yanlis"})
        assert r.status_code == 401
    r = client.post("/api/auth/login", json={"email": "sks@firat.edu.tr", "password": "Admin123!"})
    assert r.status_code == 429


B1, B2 = "Açık Basketbol Sahası 1", "Açık Basketbol Sahası 2"
TENIS2, FUTBOL2 = "Tenis Kortu 2", "Toprak Futbol Sahası 2"
PLAJ = "Plaj Voleybolu Sahası"


def test_field_catalog(fields):
    assert len(fields) == 19
    by_type = {}
    for f in fields:
        by_type[f["type"]] = by_type.get(f["type"], 0) + 1
    assert by_type == {"basketbol": 8, "tenis": 4, "futbol": 4, "voleybol": 2, "plaj_voleybolu": 1}


def test_requires_auth_and_roles(client, admin, students, fid):
    assert client.get("/api/reservations/my").status_code == 401
    assert client.get("/api/admin/stats", headers=students["ahmet.yilmaz"]).status_code == 403
    r = book(client, admin, fid(B1), next_monday(), 10)
    assert r.status_code == 403


# ---------------- Slotlar ----------------
def test_slots_reflect_reservations_and_blocks(client, students, fid):
    d1 = today() + timedelta(days=1)
    slots = client.get(f"/api/fields/{fid(B1)}/slots?date={d1}",
                       headers=students["zeynep.kaya"]).json()["slots"]
    by = {s["start_time"][:5]: s for s in slots}
    assert len(slots) == 14  # 08:00-22:00
    assert by["18:00"]["status"] == "approved"
    assert by["19:00"]["status"] == "pending" and by["19:00"]["is_mine"]
    assert by["21:00"]["status"] == "available"  # reddedilen randevu slotu boşaltır

    futbol = client.get(f"/api/fields/{fid(FUTBOL2)}/slots?date={d1}").json()["slots"]
    assert [s["status"] for s in futbol[:4]] == ["blocked"] * 4  # 08:00-12:00
    assert futbol[0]["reason"] == "Saha bakımı" and futbol[4]["status"] == "available"

    past = client.get(f"/api/fields/{fid(B1)}/slots?date={today() - timedelta(days=1)}").json()
    assert all(s["status"] == "past" for s in past["slots"])


# ---------------- Randevu kuralları ----------------
def test_booking_validation_rules(client, students, fid):
    h, f = students["mehmet.demir"], fid(B1)
    d1 = today() + timedelta(days=1)
    assert book(client, h, f, today() - timedelta(days=1), 10).status_code == 400  # geçmiş
    assert book(client, h, fid(FUTBOL2), d1, 10).status_code == 400               # kapalı
    assert book(client, h, f, d1, 6).status_code == 400                           # saat dışı
    assert book(client, h, f, d1, 22).status_code == 400                          # kapanış saati
    assert book(client, h, f, d1, 18).status_code == 409                          # dolu
    assert book(client, h, f, today() + timedelta(days=30), 12).status_code == 400  # çok ileri
    r = client.post("/api/reservations", headers=h, json={
        "field_id": f, "date": str(d1), "start_time": "10:30"})
    assert r.status_code == 422                                                   # tam saat değil


def test_weekly_limit_and_cancel(client, fid):
    h = new_student(client, 1)
    f, wk = fid(B1), next_monday()
    r1 = book(client, h, f, wk, 10)
    r2 = book(client, h, f, wk + timedelta(days=2), 11)
    assert r1.status_code == 201 and r2.status_code == 201
    r3 = book(client, h, f, wk + timedelta(days=3), 12)
    assert r3.status_code == 400 and "en fazla 2" in r3.json()["detail"]
    assert book(client, h, f, wk + timedelta(days=7), 12).status_code == 201  # sonraki hafta

    c = client.patch(f"/api/reservations/{r1.json()['id']}/cancel", headers=h)
    assert c.status_code == 200 and c.json()["status"] == "cancelled"
    assert client.patch(f"/api/reservations/{r1.json()['id']}/cancel", headers=h).status_code == 400
    assert book(client, h, f, wk + timedelta(days=3), 12).status_code == 201  # iptal limiti açar

    other = new_student(client, 2)
    assert client.patch(f"/api/reservations/{r2.json()['id']}/cancel", headers=other).status_code == 404

    mine = client.get("/api/reservations/my", headers=h).json()
    assert len(mine) == 4


def test_cannot_cancel_within_six_hours(client, fid):
    h = new_student(client, 3)
    me = client.get("/api/auth/me", headers=h).json()
    soon = (now_local() + timedelta(hours=3)).replace(minute=0, second=0, microsecond=0)
    if soon.hour == 23:  # 23:00-00:00 aralığı end_time > start_time kısıtını ihlal eder
        soon -= timedelta(hours=1)
    with engine.begin() as conn:
        rid = conn.execute(text(
            "INSERT INTO reservations(user_id, field_id, date, start_time, end_time, status) "
            "VALUES (:u, :f, :d, :s, :e, 'approved') RETURNING id"),
            {"u": me["id"], "f": fid(PLAJ), "d": soon.date(), "s": soon.time(),
             "e": (soon + timedelta(hours=1)).time()},
        ).scalar_one()
    r = client.patch(f"/api/reservations/{rid}/cancel", headers=h)
    assert r.status_code == 400 and "6 saatten az" in r.json()["detail"]


def test_partial_unique_index_blocks_duplicates_at_db_level(client):
    with engine.connect() as conn:
        try:
            conn.execute(text(
                "INSERT INTO reservations(user_id, field_id, date, start_time, end_time, status) "
                "SELECT user_id, field_id, date, start_time, end_time, 'pending' "
                "FROM reservations WHERE status = 'approved' LIMIT 1"))
            raise AssertionError("Çift kayıt engellenmedi")
        except IntegrityError as e:
            assert "uq_reservations_active_slot" in str(e.orig)


def test_concurrent_booking_only_one_wins(client, fid):
    """Aynı slota aynı anda gelen isteklerden yalnızca biri kabul edilmeli."""
    racers = [new_student(client, 10 + i) for i in range(4)]
    f = fid(B2)
    for round_ in range(8):
        d = today() + timedelta(days=4 + round_ % 3)
        hour = 8 + round_
        barrier = threading.Barrier(len(racers))
        codes = []

        def go(h):
            barrier.wait()
            codes.append(book(client, h, f, d, hour).status_code)

        threads = [threading.Thread(target=go, args=(h,)) for h in racers]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        assert codes.count(201) == 1, codes
        assert all(c in (201, 409) for c in codes), codes
        with engine.begin() as conn:  # haftalık limit testi bozmasın
            conn.execute(text("UPDATE reservations SET status='cancelled' WHERE field_id=:f AND status='pending' AND date>=:d"),
                         {"f": f, "d": today() + timedelta(days=4)})


# ---------------- Admin ----------------
def test_admin_approve_reject(client, admin, fid):
    h = new_student(client, 4)
    rid = book(client, h, fid(TENIS2), next_monday(), 15).json()["id"]
    pending = client.get("/api/admin/reservations?status=pending", headers=admin).json()
    assert any(r["id"] == rid and r["user_email"] for r in pending)

    r = client.patch(f"/api/admin/reservations/{rid}/approve", headers=admin)
    assert r.status_code == 200 and r.json()["status"] == "approved"
    assert client.patch(f"/api/admin/reservations/{rid}/approve", headers=admin).status_code == 400
    assert client.patch(f"/api/admin/reservations/{rid}/reject", headers=admin, json={"reason": ""}).status_code == 422
    r = client.patch(f"/api/admin/reservations/{rid}/reject", headers=admin, json={"reason": "Resmi etkinlik"})
    assert r.json()["status"] == "rejected" and r.json()["admin_note"] == "Resmi etkinlik"


def test_block_auto_rejects_and_unblock(client, admin, fid):
    h, other = new_student(client, 5), new_student(client, 6)
    f, d = fid(B1), next_monday() + timedelta(days=4)
    assert book(client, h, f, d, 15).status_code == 201
    r = client.post("/api/admin/blocked-slots", headers=admin, json={
        "field_id": f, "date": str(d), "start_time": "14:00", "end_time": "17:00", "reason": "Turnuva"})
    assert r.status_code == 201 and r.json()["auto_rejected"] == 1
    assert book(client, other, f, d, 16).status_code == 400
    assert any(b["id"] == r.json()["id"] for b in client.get("/api/admin/blocked-slots", headers=admin).json())
    assert client.delete(f"/api/admin/blocked-slots/{r.json()['id']}", headers=admin).status_code == 204
    assert book(client, other, f, d, 16).status_code == 201


def test_stats(client, admin, fields):
    s = client.get("/api/admin/stats", headers=admin).json()
    assert len(s["fields"]) == len(fields) and len(s["daily"]) == 7
    assert s["total_active_reservations"] >= s["pending_count"]
    assert 0 <= s["week_occupancy_rate"] <= 100


def test_public_config_and_frontend(client):
    c = client.get("/api/config").json()
    assert c["demo_mode"] is True and c["email_domain"] == "firat.edu.tr"
    assert client.get("/").status_code == 200
    assert client.get("/static/styles.css").status_code == 200
