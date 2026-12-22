# Fırat Üniversitesi · Kampüs Spor Sahası Randevu Sistemi (MVP)

SKS Daire Başkanlığı ve öğrenciler için çifte rezervasyonu veritabanı seviyesinde engelleyen saha randevu sistemi.

**Teknolojiler:** FastAPI · SQLAlchemy 2.0 (sync) · Pydantic v2 · PostgreSQL 16 · JWT + bcrypt · HTML + Tailwind (CDN) + Vanilla JS

## Hızlı Başlangıç

```bash
docker compose up --build
```

- Uygulama: http://localhost:8000
- API dokümantasyonu (Swagger): http://localhost:8000/docs

İlk açılışta tablolar oluşturulur ve örnek veriler (5 saha, 1 admin, 3 öğrenci, örnek randevular ve kapalı saatler) eklenir. Seed idempotenttir: veritabanında kullanıcı varsa tekrar çalışmaz. Sıfırdan başlamak için:

```bash
docker compose down -v && docker compose up --build
```

### Demo hesapları

| Rol | E-posta | Şifre |
|---|---|---|
| SKS Yetkilisi | `sks@firat.edu.tr` | `Admin123!` |
| Öğrenci | `ahmet.yilmaz@firat.edu.tr` | `Ogrenci123!` |
| Öğrenci | `zeynep.kaya@firat.edu.tr` | `Ogrenci123!` |
| Öğrenci | `mehmet.demir@firat.edu.tr` | `Ogrenci123!` |

### Docker olmadan geliştirme

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export DATABASE_URL=postgresql+psycopg://saha:saha_pass@localhost:5432/saha_randevu
uvicorn app.main:app --reload
```

Seed'i elle çalıştırmak için: `python -m app.seed`

## Kayıt ve E-posta Doğrulama (simülasyon)

1. `POST /api/auth/register` yalnızca `@firat.edu.tr` adreslerini kabul eder.
2. Gerçek SMTP yerine 6 haneli kod **API yanıtında** (`verification_code`) döner ve **sunucu loguna** yazılır (`[E-POSTA SİMÜLASYONU]`).
3. `POST /api/auth/verify` ile kod doğrulanır ve doğrudan oturum açılır. Doğrulanmamış hesaplar giriş yapamaz.

> Üretimde `verification_code` alanı yanıttan çıkarılmalı ve gerçek bir e-posta servisi bağlanmalıdır.

## İş Kuralları

| Kural | Uygulama |
|---|---|
| 1 saatlik sabit slotlar | Sahanın `open_hour`–`close_hour` aralığından üretilir; başlangıç tam saat olmalı |
| Çifte rezervasyon yok | `uq_reservations_active_slot` partial unique index: `(field_id, date, start_time) WHERE status IN ('pending','approved')` → çakışmada **409** |
| Haftada en fazla 2 aktif randevu | Pazartesi–Pazar haftası; kullanıcı satırı `FOR UPDATE` ile kilitlenir, paralel isteklerle limit aşılamaz |
| Geçmişe randevu yok | Europe/Istanbul saatine göre kontrol edilir |
| En fazla 14 gün sonrası | `MAX_DAYS_AHEAD` ile ayarlanabilir |
| Kapalı slotlar | `blocked_slots` ile çakışan slotlar "Kapalı" görünür, randevu alınamaz |
| İptal için en az 6 saat | Daha az kaldıysa **400** + Türkçe mesaj |
| Saha kapatıldığında | Çakışan aktif randevular gerekçesiyle otomatik reddedilir |

### Yarış durumu (race condition) koruması

- Randevu oluşturma tek bir transaction içinde yapılır.
- Saha satırı `FOR SHARE` ile kilitlenir; bu sırada admin aynı sahayı kapatamaz (kapatma `FOR UPDATE` alır).
- Son savunma hattı PostgreSQL partial unique index'idir: iki istek aynı anda kontrolleri geçse bile ikincisi `IntegrityError` alır ve **409 Conflict** döner.

## API Uç Noktaları

| Metot | Yol | Yetki |
|---|---|---|
| POST | `/api/auth/register` | — |
| POST | `/api/auth/verify` | — |
| POST | `/api/auth/login` | — |
| GET | `/api/auth/me` | Giriş |
| GET | `/api/fields` | — |
| GET | `/api/fields/{id}/slots?date=YYYY-MM-DD` | — (token varsa `is_mine` döner) |
| POST | `/api/reservations` | Öğrenci |
| GET | `/api/reservations/my` | Öğrenci |
| PATCH | `/api/reservations/{id}/cancel` | Öğrenci |
| GET | `/api/admin/reservations?status=pending` | Admin |
| PATCH | `/api/admin/reservations/{id}/approve` | Admin |
| PATCH | `/api/admin/reservations/{id}/reject` (`{"reason": "..."}`) | Admin |
| GET | `/api/admin/blocked-slots` | Admin |
| POST | `/api/admin/blocked-slots` | Admin |
| DELETE | `/api/admin/blocked-slots/{id}` | Admin |
| GET | `/api/admin/stats?week_of=YYYY-MM-DD` | Admin |

Slot durumları: `available` · `pending` · `approved` · `blocked` · `past`

Tüm hata mesajları `{"detail": "<Türkçe açıklama>"}` biçimindedir.

## Ortam Değişkenleri

| Değişken | Varsayılan |
|---|---|
| `DATABASE_URL` | `postgresql+psycopg://saha:saha_pass@localhost:5432/saha_randevu` |
| `JWT_SECRET` | geliştirme anahtarı (**üretimde mutlaka değiştirin**) |
| `JWT_EXPIRE_MINUTES` | `720` |
| `APP_TIMEZONE` | `Europe/Istanbul` |
| `MAX_ACTIVE_PER_WEEK` | `2` |
| `CANCEL_MIN_HOURS` | `6` |
| `MAX_DAYS_AHEAD` | `14` |
| `SEED_ON_STARTUP` | `true` |

## MVP Sınırları / Sonraki Adımlar

- Şema `create_all` ile oluşturuluyor; üretimde Alembic migration'larına geçilmeli.
- Gerçek SMTP entegrasyonu ve şifre sıfırlama yok.
- Tailwind CDN kullanılıyor; üretimde derlenmiş CSS tercih edilmeli.
