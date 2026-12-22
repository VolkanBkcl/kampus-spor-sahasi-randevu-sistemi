# Fırat Üniversitesi · Kampüs Spor Sahası Randevu Sistemi

[![Testler](https://github.com/VolkanBkcl/kampus-spor-sahasi-randevu-sistemi/actions/workflows/tests.yml/badge.svg)](https://github.com/VolkanBkcl/kampus-spor-sahasi-randevu-sistemi/actions/workflows/tests.yml)

Öğrencilerin kampüsteki basketbol, futbol, voleybol, tenis ve plaj voleybolu sahaları için çevrim içi randevu almasını; SKS Daire Başkanlığı'nın da talepleri tek ekrandan onaylamasını, sahaları bakım veya turnuva için kapatmasını ve doluluğu izlemesini sağlayan web uygulaması.

**Teknolojiler:** Python 3.12 · FastAPI · SQLAlchemy 2.0 · Pydantic v2 · PostgreSQL 16 · JWT + bcrypt · HTML + Tailwind CSS + Vanilla JS · Docker Compose

| Saha takvimi | SKS yönetim paneli |
|---|---|
| ![Saha takvimi](docs/screenshots/02-saha-takvimi.png) | ![SKS yönetim paneli](docs/screenshots/05-sks-yonetim-paneli.png) |
| **Randevularım** | **Mobil görünüm** |
| ![Randevularım](docs/screenshots/04-randevularim.png) | <img src="docs/screenshots/07-mobil.png" width="260" alt="Mobil görünüm" /> |

Diğer ekranlar: [Giriş](docs/screenshots/01-giris.png) · [Randevu onayı](docs/screenshots/03-randevu-onay.png) · [KVKK aydınlatma metni](docs/screenshots/06-kvkk.png)

---

## Özellikler

**Öğrenci**
- Yalnızca `@firat.edu.tr` e-postasıyla kayıt; 6 haneli kodla e-posta doğrulama
- Saha ve tarih seçip 1 saatlik slotları renkli kartlarla görme (müsait, onay bekliyor, dolu, kapalı/geçmiş)
- Tek tıkla randevu talebi, isteğe bağlı not
- Aktif ve geçmiş randevuları görme; maça en az 6 saat kala iptal

**SKS yetkilisi**
- Bekleyen talepleri onaylama veya gerekçeli reddetme
- Bakım, turnuva veya etkinlik için saha/saat aralığı kapatma (çakışan randevular gerekçesiyle otomatik reddedilir)
- Haftalık doluluk özeti: toplam aktif randevu, bekleyen talep, saha bazında doluluk oranı

**Güvenilirlik ve güvenlik**
- Çifte rezervasyon veritabanı seviyesinde imkânsız (PostgreSQL partial unique index)
- Aynı anda gelen taleplerde yalnızca biri kabul edilir, diğerleri `409 Conflict` alır
- Şifreler bcrypt ile saklanır; oturumlar JWT ile yönetilir
- Doğrulama kodunda 5 hatalı denemeden sonra kod geçersiz olur; girişte hatalı deneme sınırı vardır
- Gerçek kurulum modunda güvensiz ayarlarla (varsayılan şifre, zayıf anahtar, e-posta sunucusu yok) uygulama başlamayı reddeder
- KVKK aydınlatma metni ve kayıt sırasında onay
- Tüm hata mesajları Türkçe

---

## Hızlı Başlangıç (Demo)

Gereken tek şey [Docker](https://docs.docker.com/get-docker/).

```bash
docker compose up --build
```

- Uygulama: http://localhost:8000
- API dokümantasyonu: http://localhost:8000/docs

Demo modunda örnek sahalar, hesaplar, randevular ve kapalı saatler otomatik eklenir. Gerçek e-posta gönderilmez; doğrulama kodu ekranda gösterilir.

| Rol | E-posta | Şifre |
|---|---|---|
| SKS yetkilisi | `sks@firat.edu.tr` | `Admin123!` |
| Öğrenci | `ahmet.yilmaz@firat.edu.tr` | `Ogrenci123!` |
| Öğrenci | `zeynep.kaya@firat.edu.tr` | `Ogrenci123!` |
| Öğrenci | `mehmet.demir@firat.edu.tr` | `Ogrenci123!` |

Verileri sıfırlayıp baştan başlamak için:

```bash
docker compose down -v && docker compose up --build
```

> 8000 portu doluysa `APP_PORT=8080 docker compose up --build` ile başka bir port kullanabilirsiniz.

---

## Gerçek Kurulum (Üniversite Sunucusu)

> Demo hesapları ve şifreleri bu herkese açık depoda yazılıdır. Gerçek kurulumda **mutlaka** `DEMO_MODE=false` kullanın.

1. Ayar dosyasını oluşturun:
   ```bash
   cp .env.example .env
   ```
2. `.env` içindeki değerleri doldurun:
   - `JWT_SECRET`: `openssl rand -hex 32` çıktısı
   - `POSTGRES_PASSWORD`: güçlü bir şifre
   - `ADMIN_EMAIL` / `ADMIN_PASSWORD`: ilk SKS yönetici hesabı (en az 10 karakter)
   - `SMTP_*`: üniversitenin e-posta sunucusu bilgileri (Bilgi İşlem Daire Başkanlığı'ndan alınır)
3. Başlatın:
   ```bash
   docker compose up -d --build
   ```

`DEMO_MODE=false` olduğunda:
- Demo öğrenciler ve örnek randevular **eklenmez**; yalnızca sahalar ve `.env`'deki yönetici hesabı oluşturulur.
- Doğrulama kodu API yanıtında **dönmez**, yalnızca e-postayla gönderilir.
- Ayarlardan biri güvensizse uygulama başlamaz ve sorunu loglara Türkçe yazar:
  ```bash
  docker compose logs backend
  ```

### Bilgi İşlem için kontrol listesi

- [ ] Sunucuda Docker ve Docker Compose kurulu
- [ ] `.env` dosyası oluşturuldu, tüm gizli değerler değiştirildi
- [ ] SMTP bilgileri tanımlandı; test kaydıyla doğrulama e-postasının geldiği görüldü
- [ ] Uygulamanın önüne HTTPS sağlayan bir ters vekil sunucu (nginx vb.) konuldu
- [ ] Veritabanı yedeği planlandı (ör. günlük `pg_dump`, bkz. aşağıda)
- [ ] KVKK aydınlatma metni üniversitenin KVKK birimince onaylandı
- [ ] Saha listesi, çalışma saatleri ve kapasiteler SKS ile teyit edildi (aydınlatması olmayan sahalarda kapanış saati)

### Yedekleme

```bash
docker compose exec db pg_dump -U saha saha_randevu > yedek_$(date +%F).sql
```

### Sahalar

Sahalar, SKS Daire Başkanlığı web sitesindeki tesis listesine göre tanımlıdır (toplam 19 saha):

| Tesis | Sahalar |
|---|---|
| Açık basketbol sahaları | 6 saha |
| Tenis kortları | 2 kort |
| Toprak futbol sahaları | 3 saha |
| Tıp Fakültesi önü spor kompleksi | Voleybol, basketbol, futbol, tenis kortu |
| Plaj voleybolu | 1 saha |
| Kapalı Spor Salonu önü spor kompleksi | Voleybol, basketbol, tenis kortu |

Sahalar ilk kurulumda [`backend/app/seed.py`](backend/app/seed.py) içindeki `FIELDS` listesinden oluşturulur. Çalışma saatleri (şu an tümü 08:00–22:00) ve kapasiteler tahminidir; kurulumdan önce SKS ile teyit edilip bu listede güncellenmelidir. Liste yalnızca veritabanı boşken uygulanır; değişiklikten sonra demo ortamında `docker compose down -v` ile sıfırlayın.

---

## İş Kuralları

| Kural | Uygulama |
|---|---|
| 1 saatlik sabit slotlar | Sahanın açılış–kapanış saatlerinden üretilir |
| Çifte rezervasyon yok | `(field_id, date, start_time) WHERE status IN ('pending','approved')` partial unique index → `409` |
| Haftada en fazla 2 aktif randevu | Pazartesi–Pazar haftası; öğrencinin paralel istekleri satır kilidiyle sıraya alınır |
| Geçmişe randevu yok | Türkiye saatine (Europe/Istanbul) göre |
| En fazla 14 gün sonrası | `MAX_DAYS_AHEAD` ile ayarlanabilir |
| Kapalı saatler | Çakışan slotlar "Kapalı" görünür ve randevu alınamaz |
| İptal için en az 6 saat | Daha az kaldıysa `400` + Türkçe açıklama |
| Saha kapatıldığında | Çakışan aktif randevular gerekçesiyle otomatik reddedilir |

### Yarış durumu (race condition) koruması

1. Randevu oluşturma tek bir veritabanı işlemi (transaction) içinde yapılır.
2. Saha satırı paylaşımlı kilitle (`FOR SHARE`) okunur; bu sırada aynı saha kapatılamaz.
3. Öğrenci satırı kilitlenir; aynı öğrencinin eşzamanlı istekleri haftalık sınırı aşamaz.
4. Son savunma hattı partial unique index'tir: iki istek tüm kontrolleri aynı anda geçse bile ikincisi `409 Conflict` alır.

Bu davranış otomatik testlerde aynı slota eşzamanlı isteklerle doğrulanır.

---

## API

Tam ve etkileşimli dokümantasyon: http://localhost:8000/docs

| Metot | Yol | Yetki |
|---|---|---|
| POST | `/api/auth/register` | — |
| POST | `/api/auth/verify` | — |
| POST | `/api/auth/login` | — |
| GET | `/api/auth/me` | Giriş |
| GET | `/api/fields` | — |
| GET | `/api/fields/{id}/slots?date=YYYY-MM-DD` | — |
| POST | `/api/reservations` | Öğrenci |
| GET | `/api/reservations/my` | Öğrenci |
| PATCH | `/api/reservations/{id}/cancel` | Öğrenci |
| GET | `/api/admin/reservations?status=pending` | SKS |
| PATCH | `/api/admin/reservations/{id}/approve` | SKS |
| PATCH | `/api/admin/reservations/{id}/reject` | SKS |
| GET | `/api/admin/blocked-slots` | SKS |
| POST | `/api/admin/blocked-slots` | SKS |
| DELETE | `/api/admin/blocked-slots/{id}` | SKS |
| GET | `/api/admin/stats` | SKS |
| GET | `/api/health`, `/api/config` | — |

Slot durumları: `available` · `pending` · `approved` · `blocked` · `past`

---

## Testler

Testler gerçek bir PostgreSQL'e karşı çalışır (kilitler ve partial index SQLite ile test edilemez). Her push'ta GitHub Actions'ta otomatik çalışır.

```bash
cd backend
pip install -r requirements-dev.txt
TEST_DATABASE_URL=postgresql+psycopg://saha:saha_pass@localhost:5432/saha_test pytest
```

> Test veritabanının tüm tabloları silinip yeniden oluşturulur; gerçek veritabanını kullanmayın.

Kapsanan senaryolar: e-posta alan adı kontrolü, KVKK onayı, doğrulama akışı ve deneme sınırı, giriş sınırı, rol yetkileri, slot durumları, tüm randevu kuralları, haftalık sınır, 6 saat iptal kuralı, veritabanı seviyesinde çift kayıt engeli, eşzamanlı randevu yarışı, onay/ret, saha kapatma ve istatistikler.

---

## Proje Yapısı

```text
├── docker-compose.yml
├── .env.example              # Gerçek kurulum ayar şablonu
├── backend/
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── requirements-dev.txt
│   ├── app/
│   │   ├── main.py           # Uygulama, hata yönetimi, başlangıç kontrolleri
│   │   ├── config.py         # Ortam değişkenleri
│   │   ├── database.py
│   │   ├── models.py         # Tablolar, indeksler, kısıtlar
│   │   ├── schemas.py        # İstek/yanıt doğrulama
│   │   ├── auth.py           # JWT, bcrypt, rol kontrolleri
│   │   ├── services.py       # Slot ve zaman hesapları
│   │   ├── mailer.py         # SMTP doğrulama e-postası
│   │   ├── ratelimit.py      # Hatalı giriş sınırı
│   │   ├── seed.py           # Başlangıç verisi
│   │   └── routers/          # auth, fields, reservations, admin
│   └── tests/
├── frontend/
│   ├── index.html
│   ├── app.js
│   ├── styles.css            # Derlenmiş Tailwind (internet bağlantısı gerekmez)
│   ├── src/input.css
│   └── tailwind.config.js
└── docs/screenshots/
```

Arayüzde stil değişikliği yaptıktan sonra CSS'i yeniden derleyin (yalnızca geliştirme için Node.js gerekir):

```bash
cd frontend && npm install && npm run build:css
```

---

## Ortam Değişkenleri

| Değişken | Varsayılan | Açıklama |
|---|---|---|
| `DEMO_MODE` | `true` | Gerçek kurulumda `false` |
| `APP_PORT` | `8000` | Yayın portu |
| `POSTGRES_PASSWORD` | `saha_pass` | Veritabanı şifresi |
| `JWT_SECRET` | geliştirme anahtarı | En az 32 karakter, rastgele |
| `JWT_EXPIRE_MINUTES` | `720` | Oturum süresi |
| `ADMIN_EMAIL` / `ADMIN_PASSWORD` | demo değerleri | İlk SKS yönetici hesabı |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`, `SMTP_STARTTLS` | boş | E-posta sunucusu |
| `MAX_ACTIVE_PER_WEEK` | `2` | Haftalık aktif randevu sınırı |
| `CANCEL_MIN_HOURS` | `6` | İptal için gereken en az süre |
| `MAX_DAYS_AHEAD` | `14` | En ileri randevu günü |
| `CORS_ORIGINS` | boş | Arayüz başka alan adındaysa |

---

## Bilinen Sınırlar ve Yol Haritası

- Veritabanı şeması ilk açılışta oluşturulur; şema değişiklikleri için Alembic göç (migration) altyapısı eklenmeli.
- Şifre sıfırlama ve "kodu tekrar gönder" yok (aynı bilgilerle tekrar kayıt yeni kod üretir).
- Giriş sınırlayıcı bellek içidir; birden fazla sunucu örneğiyle çalışılacaksa Redis tabanlı bir çözüme geçilmeli.
- Sahalar arayüzden eklenip düzenlenemiyor (şimdilik `seed.py` üzerinden).
- İleride: üniversite tek oturum açma (SSO) entegrasyonu, e-posta ile onay/ret bildirimi, maç gününde hatırlatma.
