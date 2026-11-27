"""Közös Google-belépés és jogosultság-ellenőrzés a Bábolna Sped Streamlit appokhoz.

Ugyanez a fájl kerül a portálba és minden app repójába. Használat egy appban,
közvetlenül a ``st.set_page_config`` / arculat után:

    from bsp_guard import require_access
    user = require_access('korfuvar')   # a kulcs az "appok" fül "kulcs" oszlopából

Ha a látogató nincs belépve, vagy nincs joga az apphoz, a függvény a belépő /
elutasító képernyőt mutatja, és megállítja az app futását (``st.stop``).
Ha a jogosultságtábla nem olvasható, az app NEM nyílik meg (zárt alapállapot).

Szükséges Secrets (Streamlit Cloud → Settings → Secrets), minta: .streamlit/secrets.toml.example
  [auth]                      Google OAuth (redirect_uri appokként más!)
  [portal]                    sheet_id, admin_emails, portal_url
  [gcp_service_account]       a táblázat olvasásához (a régi google_service_account név is jó)
"""
from __future__ import annotations

import html

import streamlit as st

APPS_SHEET = 'appok'
PERMS_SHEET = 'jogosultsag'
APP_COLUMNS = ['kulcs', 'nev', 'leiras', 'url', 'sorrend', 'aktiv']
PERM_COLUMNS = ['email', 'app']
SERVICE_ACCOUNT_KEYS = ('gcp_service_account', 'google_service_account')
CACHE_SECONDS = 120  # ennyi idő alatt ér el minden apphoz egy jogosultság-módosítás

NAVY, YELLOW, MUTED, BORDER = '#2A3756', '#F2E47D', '#5B6475', '#E3E6EC'


class GuardError(RuntimeError):
    """Beállítási hiba, amit a felhasználónak érthetően kell megmutatni."""


def norm(value) -> str:
    return str(value or '').strip().lower()


def is_active(value) -> bool:
    return norm(value) not in {'nem', 'false', '0', 'no', 'n'}


def portal_settings() -> dict:
    try:
        return dict(st.secrets.get('portal', {}))
    except FileNotFoundError:
        return {}


def admin_emails() -> set[str]:
    return {norm(e) for e in portal_settings().get('admin_emails', []) if norm(e)}


def service_account_info() -> dict:
    for key in SERVICE_ACCOUNT_KEYS:
        if key in st.secrets:
            return dict(st.secrets[key])
    raise GuardError('A Secretsből hiányzik a [gcp_service_account] szakasz.')


@st.cache_resource(show_spinner=False)
def spreadsheet():
    import gspread

    sheet_id = portal_settings().get('sheet_id', '').strip()
    if not sheet_id:
        raise GuardError('A Secrets [portal] szakaszából hiányzik a sheet_id.')
    info = service_account_info()
    try:
        return gspread.service_account_from_dict(info).open_by_key(sheet_id)
    except (gspread.SpreadsheetNotFound, PermissionError) as exc:
        raise GuardError('A jogosultságtáblázat nem nyitható meg. Oszd meg szerkesztőként ezzel a címmel: '
                         f'{info.get("client_email", "(szolgáltatásfiók)")}') from exc
    except gspread.exceptions.APIError as exc:
        raise GuardError(f'Google Sheets hiba: {exc}') from exc


def read_table(name: str, columns: list[str]) -> list[dict]:
    import gspread

    try:
        rows = spreadsheet().worksheet(name).get_all_values()
    except gspread.WorksheetNotFound:
        return []
    if not rows:
        return []
    header = [norm(h) for h in rows[0]]
    out = []
    for row in rows[1:]:
        if not any(str(c).strip() for c in row):
            continue
        rec = {}
        for col in columns:
            i = header.index(col) if col in header else -1
            rec[col] = str(row[i]).strip() if 0 <= i < len(row) else ''
        out.append(rec)
    return out


@st.cache_data(ttl=CACHE_SECONDS, show_spinner=False)
def load_permissions() -> tuple[list[dict], list[dict]]:
    apps = read_table(APPS_SHEET, APP_COLUMNS)
    for a in apps:
        a['kulcs'] = norm(a['kulcs'])
    perms = [{'email': norm(p['email']), 'app': norm(p['app'])} for p in read_table(PERMS_SHEET, PERM_COLUMNS)]
    return [a for a in apps if a['kulcs']], [p for p in perms if p['email'] and p['app']]


def allowed_app_keys(email: str) -> set[str]:
    email = norm(email)
    apps, perms = load_permissions()
    active = {a['kulcs'] for a in apps if is_active(a['aktiv'])}
    if email in admin_emails():
        return active
    return {p['app'] for p in perms if p['email'] == email} & active


def current_email() -> str:
    return norm(st.user.get('email')) if st.user.is_logged_in else ''


def _card(title: str, text: str, tone: str = 'info'):
    accent = YELLOW if tone == 'info' else '#E9A3A3'
    st.markdown(f'''<div style="max-width:560px;margin:48px auto 16px;background:#fff;border:1px solid {BORDER};
        border-top:6px solid {accent};border-radius:16px;padding:28px 32px;text-align:center">
        <h2 style="margin:0 0 8px;color:{NAVY};font-family:Montserrat,sans-serif">{title}</h2>
        <p style="margin:0;color:{MUTED};font-size:15px">{text}</p></div>''', unsafe_allow_html=True)


def _centered():
    return st.columns([1, 1.2, 1])[1]


def login_screen(title='Belépés szükséges',
                 text='Ez az alkalmazás csak engedélyezett Google-fiókkal használható.'):
    _card(title, text)
    with _centered():
        if st.button('Belépés Google-fiókkal', type='primary', use_container_width=True):
            st.login()


def logout_button(label='Kilépés', key='bsp_logout', wide=False):
    if st.button(label, key=key, use_container_width=wide):
        st.logout()


def require_access(app_key: str) -> dict:
    """Csak belépett és jogosult felhasználónak engedi tovább az appot."""
    app_key = norm(app_key)
    if not st.user.is_logged_in:
        login_screen()
        st.stop()
    email = current_email()
    if not email or st.user.get('email_verified') is False:
        _card('Ellenőrizetlen fiók', 'Ezzel a Google-fiókkal nem lehet belépni.', 'deny')
        with _centered():
            logout_button(key='bsp_logout_unverified', wide=True)
        st.stop()
    try:
        ok = app_key in allowed_app_keys(email)
    except Exception as exc:  # zárt alapállapot: hiba esetén nincs belépés
        st.error(f'A jogosultság most nem ellenőrizhető, ezért az alkalmazás nem nyílik meg. ({exc})')
        st.stop()
    if not ok:
        portal = portal_settings().get('portal_url', '')
        link = f' <a href="{portal}" target="_top">Vissza a portálra</a>' if portal else ''
        _card('Nincs hozzáférésed',
              f'A(z) <b>{html.escape(email)}</b> fiók ehhez az alkalmazáshoz nem kapott jogot. '
              f'Kérj hozzáférést az adminisztrátortól.{link}', 'deny')
        with _centered():
            logout_button('Kilépés / másik fiók', key='bsp_logout_denied', wide=True)
        st.stop()
    return {'email': email, 'name': st.user.get('name') or email, 'admin': email in admin_emails()}
