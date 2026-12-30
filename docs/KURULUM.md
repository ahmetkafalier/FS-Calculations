# Sunucuya kurulum (vep.duzmuhendis.com)

VEP tek bir Python uygulamasıdır: API ve arayüz aynı adresten sunulur, projeler sunucudaki bir klasörde (çalışma
alanı) durur. Kullanıcı hesabı yok; takımın tek bir şifresi var (K-018). WordPress sitesi olduğu gibi kalır, VEP bir
alt alan adında çalışır: **vep.duzmuhendis.com**.

## Hangi yol?

Hosting panelinde (cPanel) **Software → Setup Python App** var mı ve **Python 3.12 ya da üstü** seçilebiliyor mu?

| Durum | Yol |
| --- | --- |
| Var, 3.12+ seçilebiliyor | **A. Aynı hosting (cPanel)**. Ek maliyet yok. |
| Yok ya da en fazla 3.11 | **B. Küçük sunucu (VPS)**, ≈ 4–5 €/ay. Alan adı aynı kalır, yalnız alt alan adı VPS'e yönlenir. |
| A denendi, `pip install` numpy/scipy kurarken hata verdi | B |

A'da uygulama boşta kalınca Passenger süreci kapatır; ilk istek 5–10 s sürebilir (numpy/scipy yükleniyor). B'de
uygulama sürekli açıktır. Ortak düzenleme için ikisi de uygundur: aynı anda gelen kayıtlar sıraya girer, arada başkası
kaydettiyse arayüz bunu söyleyip en son hâli yükler.

## Ortam değişkenleri

| Değişken | Ne | Örnek |
| --- | --- | --- |
| `VEP_TEAM_PASSWORD` | Takımın şifresi. **Dışarıya açık kurulumda zorunlu say**; yoksa adresi bilen herkes düzenler | uzun, tahmin edilemez bir cümle |
| `VEP_SECRET` | Oturum imza anahtarı. `python3 -c "import secrets; print(secrets.token_hex(32))"` | 64 hex karakter |
| `VEP_WORKSPACE` | Projelerin klasörü (kalıcı, `public_html` dışında) | `/home/kullanici/vep/workspace` |
| `VEP_UI_DIR` | Derlenmiş arayüz (`ui/dist`) | `/home/kullanici/vep/ui/dist` |

Şifre değişince bütün oturumlar düşer; herkes yeni şifreyle yeniden girer. Şifreyi takım kanalında paylaş, açık
yerde değil.

## A. cPanel "Setup Python App"

1. **Alt alan adı:** cPanel → Domains → `vep.duzmuhendis.com` oluştur. Belge kökü önemli değil (Passenger yönetir).
2. **Dosyalar:** Bilgisayarında arayüzü derle (`cd ui && npm ci && npm run build`). Sunucuda `~/vep` klasörüne şunları
   yükle (File Manager ya da SFTP): `src/`, `pyproject.toml`, `README.md`, `ui/dist/`, `deploy/passenger_wsgi.py`
   (kök klasöre, adı `passenger_wsgi.py` olarak). `~/vep/workspace` klasörünü oluştur.
3. **Python uygulaması:** Setup Python App → Create Application:
   - Python version: 3.12 (ya da üstü)
   - Application root: `vep`
   - Application URL: `vep.duzmuhendis.com`
   - Application startup file: `passenger_wsgi.py`, Application entry point: `application`
   - Environment variables: yukarıdaki dört değişken.
4. **Paketler:** Uygulama sayfasındaki sanal ortam komutunu terminalde çalıştır (`source .../bin/activate`), sonra
   `cd ~/vep && pip install ".[cpanel]"`. Terminal yoksa "Run Pip Install" yerine sağlayıcıdan SSH iste.
5. **SSL:** cPanel → SSL/TLS Status → `vep.duzmuhendis.com` için AutoSSL çalıştır.
6. **Başlat:** Restart. `https://vep.duzmuhendis.com/health` → `{"status":"ok"}`; ana adres giriş ekranını açar.

Hata olursa uygulama klasöründeki `stderr.log` ya da cPanel → Errors'a bak.

## B. VPS (Docker + otomatik HTTPS)

1. **Sunucu:** Ubuntu 24.04, 2 GB RAM yeterli (ör. Hetzner CX22). Docker kur:
   `curl -fsSL https://get.docker.com | sh`.
2. **DNS:** Alan adını yönettiğin yerde (hosting panelinde Zone Editor) bir **A kaydı** ekle:
   `vep` → VPS'in IP adresi. WordPress'in kayıtlarına dokunma.
3. **Kod:** `git clone https://github.com/ahmetkafalier/FS-Calculations.git /opt/vep && cd /opt/vep`
4. **Ayar:** `cp deploy/.env.example deploy/.env` ve şifre ile anahtarı yaz.
5. **Çalıştır:** `docker compose -f deploy/docker-compose.yml up -d --build`. Caddy, DNS kaydı yayılınca HTTPS
   sertifikasını kendisi alır.
6. **Kontrol:** `https://vep.duzmuhendis.com/health`.

Güncelleme: `git pull && docker compose -f deploy/docker-compose.yml up -d --build`. Projeler `vep-data` biriminde
durur, güncellemede silinmez.

## İlk veri

Giriş yap → **Projeler** → "Gate VD'den içe aktar" (Gate VD proje JSON'u + kendi .tir dosyan; depoda lastik verisi yok) ya da
"Yeni proje". Yerel bilgisayardaki bir proje klasörü de doğrudan çalışma alanına kopyalanabilir.

## Yedekleme

Çalışma alanı düz JSON dosyalarıdır; klasörü kopyalamak yedektir.

- A: cPanel → Cron Jobs → her gece `~/vep/deploy/backup.sh ~/vep/workspace ~/vep-yedek` (14 gün saklar).
  `deploy/backup.sh` dosyasını da yükle.
- B: `docker compose -f deploy/docker-compose.yml exec -T vep sh -c 'tar czf - -C /data .' > vep-$(date +%F).tgz`;
  cron'a ekle ve sunucu dışına kopyala.

Geri yükleme: uygulamayı durdur, yedeği çalışma alanına aç, başlat. `ProjectSession.open` revizyon zincirini ve
dosya özetlerini doğrular; bozuk proje listede görünmez.

## Güvenlik notları

- Veri taşıyan bütün uçlar şifre ister; `/health`, `/docs` (yalnız API tanımı) ve arayüz dosyaları açıktır.
- Hatalı şifre IP başına 15 dakikada 8 denemeyle sınırlıdır.
- Çerez `HttpOnly`, `SameSite=Lax`, HTTPS'te `Secure`; 30 gün geçerli.
- Yükleme boyutu: B'de Caddy 5 MB'ı aşan isteği reddeder; A'da sağlayıcının sınırı geçerlidir.
- Kim neyi değiştirdi: hesap olmadığı için revizyondaki "Yapan" alanı kişinin yazdığıdır, doğrulanmaz.
