"""Admin felület: alkalmazások és Google-fiók jogosultságok szerkesztése a Google Sheetben."""
from __future__ import annotations

import re

import pandas as pd
import streamlit as st

from bsp_guard import (APP_COLUMNS, APPS_SHEET, PERM_COLUMNS, PERMS_SHEET, GuardError, admin_emails, is_active,
                       load_permissions, norm, service_account_info, spreadsheet)

KEY_RE = re.compile(r'^[a-z0-9][a-z0-9_-]{1,39}$')
EMAIL_RE = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')


def _explain(exc) -> str:
    code = getattr(exc, 'code', None)
    try:
        sa = service_account_info().get('client_email', 'a szolgáltatásfiók')
    except Exception:
        sa = 'a szolgáltatásfiók'
    if code == 403:
        return (f'A Google nem engedi az írást (403). Oszd meg a táblázatot **Szerkesztő** joggal ezzel a címmel: '
                f'{sa} – a Megtekintő jog nem elég.')
    if code == 404:
        return 'A táblázat nem található (404). Ellenőrizd a Secretsben a sheet_id értékét.'
    if code == 429:
        return 'Túl sok kérés a Google felé (429). Várj egy percet, és próbáld újra.'
    return f'Google Sheets hiba ({code or "ismeretlen"}): {exc}'


def write_table(name: str, columns: list[str], rows: list[list]):
    import gspread

    try:
        sh = spreadsheet()
        try:
            ws = sh.worksheet(name)
        except gspread.WorksheetNotFound:
            ws = sh.add_worksheet(title=name, rows=max(100, len(rows) + 20), cols=len(columns))
        ws.clear()
        ws.update(values=[columns] + rows, range_name='A1', value_input_option='RAW')
    except gspread.exceptions.APIError as exc:
        raise GuardError(_explain(exc)) from exc
    finally:
        load_permissions.clear()


def _save(name: str, columns: list[str], rows: list[list]) -> bool:
    try:
        write_table(name, columns, rows)
        return True
    except GuardError as exc:
        st.error(f'Nem sikerült menteni. {exc}')
        return False


def _clean(value) -> str:
    return '' if value is None or (isinstance(value, float) and pd.isna(value)) else str(value).strip()


def apps_editor(apps: list[dict]):
    st.markdown('### Alkalmazások')
    st.caption('A *kulcs* rövid azonosító (pl. korfuvar), ezt írjuk az app kódjába is. '
               'Az URL az app Streamlit címe. Inaktív app senkinek sem jelenik meg.')
    df = pd.DataFrame(apps or [], columns=APP_COLUMNS)
    df['sorrend'] = pd.to_numeric(df['sorrend'], errors='coerce')
    df['sorrend'] = df['sorrend'].fillna(pd.Series(range(1, len(df) + 1), index=df.index, dtype=float))  # üres sorrend: a jelenlegi pozíció
    df['aktiv'] = pd.Series([is_active(v) for v in df['aktiv']], index=df.index, dtype=bool)
    for col in ('kulcs', 'nev', 'leiras', 'url'):
        df[col] = df[col].astype(str)
    with st.form('apps_form', border=False):
        edited = st.data_editor(
            df, num_rows='dynamic', width='stretch', hide_index=True, key='apps_editor',
            column_config={
                'kulcs': st.column_config.TextColumn('Kulcs', required=True, max_chars=40),
                'nev': st.column_config.TextColumn('Név', required=True),
                'leiras': st.column_config.TextColumn('Leírás', width='large'),
                'url': st.column_config.LinkColumn('URL', required=True),
                'sorrend': st.column_config.NumberColumn('Sorrend', step=1, format='%d'),
                'aktiv': st.column_config.CheckboxColumn('Aktív', default=True),
            })
        if not st.form_submit_button('Alkalmazások mentése', type='primary'):
            return
    rows, keys, errors = [], set(), []
    for i, r in edited.iterrows():
        key = norm(_clean(r['kulcs']))
        if not key:
            continue
        if not KEY_RE.match(key):
            errors.append(f'„{key}”: a kulcs csak kisbetű, szám, - és _ lehet (2–40 karakter).')
        if key == 'email':
            errors.append('Az „email” kulcs foglalt, válassz másikat.')
        if key in keys:
            errors.append(f'„{key}” kétszer szerepel.')
        url = _clean(r['url'])
        if not url.startswith('https://'):
            errors.append(f'„{key}”: az URL https:// kezdetű legyen.')
        keys.add(key)
        order = r['sorrend']
        rows.append([key, _clean(r['nev']) or key, _clean(r['leiras']), url,
                     '' if pd.isna(order) else int(order), 'igen' if bool(r['aktiv']) else 'nem'])
    if errors:
        st.error('Nem mentettem:\n\n- ' + '\n- '.join(errors))
        return
    if not _save(APPS_SHEET, APP_COLUMNS, rows):
        return
    st.success(f'Elmentve: {len(rows)} alkalmazás.')
    st.rerun()


def perms_editor(apps: list[dict], perms: list[dict]):
    st.markdown('### Felhasználók és jogok')
    st.caption('Soronként egy Google-fiók; pipáld be, melyik alkalmazást érheti el. '
               'Új sort a táblázat alján adhatsz hozzá. Az adminok (Secrets) mindent látnak.')
    if not apps:
        st.info('Előbb vegyél fel legalább egy alkalmazást.')
        return
    keys = [a['kulcs'] for a in apps]
    emails = sorted({p['email'] for p in perms})
    granted = {(p['email'], p['app']) for p in perms}
    df = pd.DataFrame([{'email': e, **{k: (e, k) in granted for k in keys}} for e in emails],
                      columns=['email'] + keys)
    df['email'] = df['email'].astype(str)
    for k in keys:
        df[k] = df[k].astype(bool)
    config = {'email': st.column_config.TextColumn('Google-fiók (e-mail)', required=True, width='medium')}
    config.update({a['kulcs']: st.column_config.CheckboxColumn(a['nev'] or a['kulcs'], default=False)
                   for a in apps})
    with st.form('perms_form', border=False):
        edited = st.data_editor(df, num_rows='dynamic', width='stretch', hide_index=True,
                                column_config=config, key='perms_editor')
        if not st.form_submit_button('Jogosultságok mentése', type='primary'):
            return
    rows, seen, errors = [], set(), []
    for _, r in edited.iterrows():
        email = norm(_clean(r['email']))
        if not email:
            continue
        if not EMAIL_RE.match(email):
            errors.append(f'„{email}” nem érvényes e-mail cím.')
        if email in seen:
            errors.append(f'„{email}” kétszer szerepel.')
        seen.add(email)
        rows += [[email, k] for k in keys if bool(r[k])]
    if errors:
        st.error('Nem mentettem:\n\n- ' + '\n- '.join(errors))
        return
    if not _save(PERMS_SHEET, PERM_COLUMNS, rows):
        return
    st.success(f'Elmentve: {len(seen)} fiók, {len(rows)} jogosultság. Az appokban legfeljebb 2 percen belül érvényes.')
    st.rerun()


def render_admin():
    apps, perms = load_permissions()
    apps = sorted(apps, key=lambda a: (int(a['sorrend']) if str(a['sorrend']).lstrip('-').isdigit() else 999,
                                       a['nev'].lower()))
    left, right = st.columns([3, 1])
    left.markdown('<div class="note">A változtatások a Google Sheetbe íródnak. '
                  'Az adminok listáját a Streamlit Secrets <code>[portal] admin_emails</code> sora adja.</div>',
                  unsafe_allow_html=True)
    if right.button('Táblázat újraolvasása', width='stretch'):
        load_permissions.clear()
        st.rerun()
    apps_editor(apps)
    st.divider()
    perms_editor(apps, perms)
    with st.expander('Adminok (csak olvasható)'):
        st.write(', '.join(sorted(admin_emails())) or '—')
