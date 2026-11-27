# Bábolna Sped alkalmazásportál

Google-fiókos belépés után a felhasználó csak azokat a Streamlit alkalmazásokat látja, amelyekhez jogot kapott.
Az admin (a Secretsben megadott fiók) a portál **Jogosultságok (admin)** fülén állítja be:

- az **alkalmazások** listáját (kulcs, név, leírás, URL, sorrend, aktív),
- hogy **melyik Google-fiók melyik alkalmazást** érheti el.

A jogosultságok egy Google Sheetben vannak (`appok` és `jogosultsag` fül); a portál a meglévő
szolgáltatásfiókkal olvassa és írja. A fülek az első mentéskor maguktól létrejönnek.

## Biztonság

- Belépés: a Streamlit beépített `st.login` (OpenID Connect, Google). Jelszót nem tárolunk.
- **Minden app maga is ellenőriz** a közös `bsp_guard.py` modullal, így a közvetlen `…streamlit.app` link sem kerüli meg a portált.
- Hiba esetén (pl. nem olvasható a táblázat) az app **nem nyílik meg**.
- A jogosultság-változás legfeljebb 2 percen belül minden appban érvényes.
- Titok (OAuth kliens, cookie-titok, szolgáltatásfiók-kulcs) **csak a Streamlit Secretsbe** kerül, a repóba soha. Minta: `.streamlit/secrets.toml.example`.

## Beállítás (egyszer)

1. **Google OAuth kliens** (Google Cloud Console → Google Auth Platform → Clients → Web application).
   Az *Authorized redirect URIs* listába minden app címe bekerül `/oauth2callback` végződéssel, pl.
   `https://bsp-portal.streamlit.app/oauth2callback`.
2. **Jogosultságtábla:** új, üres Google Sheet; oszd meg **szerkesztőként** a szolgáltatásfiók `client_email` címével.
   Az azonosítója a URL `/d/` és `/edit` közötti része.
3. **Streamlit Cloud:** új app ebből a repóból, `app.py`, egyéni cím: `bsp-portal`.
   A Secrets mezőbe a `.streamlit/secrets.toml.example` kitöltött változata kerül.

## Egy meglévő app bekötése

1. Másold a `bsp_guard.py` fájlt az app repójába.
2. `requirements.txt`: `streamlit[auth]>=1.50`, `gspread>=6.1`, `google-auth>=2.40`.
3. Az app elején, a `st.set_page_config` és az arculat után:
   ```python
   from bsp_guard import require_access
   user = require_access('korfuvar')   # az app kulcsa az admin felületről
   ```
4. A felső sáv „Alkalmazások” eleme legyen működő appváltó: az arculatban a
   `<span class="apps">Alkalmazások</span>` helyére `{apps_menu_html('korfuvar')}` kerüljön
   (`from bsp_guard import apps_menu_html`). Lenyílik: Portál + a felhasználó engedélyezett appjai.
5. Az app Secretsébe ugyanaz az `[auth]`, `[portal]` és `[gcp_service_account]` blokk kerül,
   de a `redirect_uri` az app **saját** címe + `/oauth2callback` (és ezt a Google kliensbe is fel kell venni).
