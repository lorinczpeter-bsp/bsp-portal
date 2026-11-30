"""Bábolna Sped alkalmazásportál: Google-belépés, appválasztó és admin jogosultságkezelés."""
from __future__ import annotations

import base64
import html
from pathlib import Path

import streamlit as st

from bsp_guard import (GuardError, admin_emails, allowed_app_keys, portal_link_html, auth_problem, current_email, is_logged_in,
                       load_permissions, login_screen, logout_button, order_key, setup_error_screen)

ROOT = Path(__file__).parent
NAVY, YELLOW, BG, BORDER, MUTED = '#2A3756', '#F2E47D', '#F4F5F8', '#E3E6EC', '#5B6475'


@st.cache_data(show_spinner=False)
def asset64(name: str) -> str:
    return base64.b64encode((ROOT / 'assets' / name).read_bytes()).decode()


def render_brand(current: str):
    fonts = ''.join(f'@font-face{{font-family:{family};src:url(data:font/ttf;base64,{asset64(filename)})}}'
                    for family, filename in [('Fira', 'FiraSans-Regular.ttf'), ('Montserrat', 'Montserrat.ttf')])
    st.markdown('<style>' + fonts + f'''
    html,body,.stApp{{font-family:Fira,sans-serif;color:#1F2937}}
    .stApp{{background:{BG}}}
    header[data-testid="stHeader"]{{display:none}}
    [data-testid="stSidebar"],[data-testid="collapsedControl"]{{display:none}}
    .block-container{{padding-top:0;max-width:1360px}}
    h1,h2,h3,h4{{font-family:Montserrat,sans-serif!important;color:{NAVY}}}
    .topbar{{background:{NAVY};color:#fff;margin:0 calc(50% - 50vw) 24px;padding:0 calc(50vw - 50% + 1rem)}}
    .topbar-in{{min-height:64px;display:flex;flex-wrap:wrap;align-items:center;gap:12px 20px}}
    .topbar img{{height:40px;background:#fff;border-radius:8px;padding:2px}}
    .crumb{{display:flex;align-items:center;gap:10px;font-size:14px}}
    .crumb .apps{{background:rgba(255,255,255,.08);padding:9px 14px;border-radius:10px}}
    .crumb .sep{{color:#7D88A3}} .crumb .cur{{color:{YELLOW};font-weight:600}}
    .topbar .who{{margin-left:auto;font-size:13px;color:#C9D0DF}}
    .pagehead h1{{margin:0;font-size:28px;letter-spacing:-.01em}}
    .pagehead p{{margin:4px 0 0;color:{MUTED};font-size:14px}}
    .note{{background:#FBF7D9;border:1px solid #E9DC7A;border-radius:12px;padding:12px 16px;
           font-size:14px;color:{NAVY};margin:6px 0 14px}}
    .tiles{{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:16px;margin:8px 0 24px}}
    a.tile{{display:flex;flex-direction:column;gap:8px;background:#fff;border:1px solid {BORDER};border-radius:14px;
            padding:20px 22px;text-decoration:none!important;color:{NAVY};min-height:132px;
            transition:border-color .15s,box-shadow .15s,transform .15s}}
    a.tile:hover{{border-color:{NAVY};box-shadow:0 6px 18px rgba(42,55,86,.10);transform:translateY(-2px)}}
    a.tile .n{{font-family:Montserrat,sans-serif;font-weight:700;font-size:18px}}
    a.tile .d{{font-size:13.5px;line-height:1.45;color:#7A8394;flex:1;display:-webkit-box;-webkit-line-clamp:2;
               -webkit-box-orient:vertical;overflow:hidden;min-height:calc(2 * 1.45em);margin-bottom:6px}}
    a.tile .go{{align-self:flex-start;background:{YELLOW};color:{NAVY};font-weight:600;font-size:13px;
               padding:6px 12px;border-radius:8px}}
    [data-testid="stTabs"] [data-baseweb="tab-highlight"]{{background:{NAVY}}}
    div.stButton>button[kind="primary"],div.stFormSubmitButton>button[kind="primary"]{{background:{YELLOW};
        color:{NAVY};border:0;border-radius:10px;font-weight:600;min-height:44px}}
    [data-testid="stExpander"]{{background:#fff;border-radius:12px}}
    .st-key-bsp_logout{{display:flex!important;justify-content:flex-end;width:100%!important}}
    .st-key-bsp_logout>*,.st-key-bsp_logout button{{width:auto!important;flex:0 0 auto}}
    [data-testid="stAlert"]{{border-radius:12px}}
    </style>''', unsafe_allow_html=True)
    who = html.escape(current_email())
    st.markdown(f'''<div class="topbar"><div class="topbar-in">
      <img src="data:image/png;base64,{asset64('logo_ui.png')}" alt="Bábolna Sped">
      <div class="crumb">{portal_link_html()}<span class="sep">/</span>
      <span class="cur">{html.escape(current)}</span></div>
      {f'<span class="who">{who}</span>' if who else ''}</div></div>''', unsafe_allow_html=True)


def render_tiles(apps: list[dict]):
    if not apps:
        st.info('Ehhez a fiókhoz még nincs engedélyezett alkalmazás. Kérj hozzáférést az adminisztrátortól.')
        return
    tiles = ''.join(
        f'<a class="tile" href="{html.escape(a["url"], quote=True)}" target="_blank" rel="noopener">'
        f'<span class="n">{html.escape(a["nev"] or a["kulcs"])}</span>'
        f'<span class="d">{html.escape(a["leiras"])}</span><span class="go">Megnyitás ↗</span></a>'
        for a in apps)
    st.markdown(f'<div class="tiles">{tiles}</div>', unsafe_allow_html=True)


def main():
    st.set_page_config(page_title='Alkalmazások | Bábolna Sped', page_icon=str(ROOT / 'assets' / 'logo_ui.png'),
                       layout='wide', initial_sidebar_state='collapsed')
    problem = auth_problem()
    if problem:
        render_brand('Beállítás')
        setup_error_screen(problem)
        return
    if not is_logged_in():
        render_brand('Belépés')
        login_screen('Web alkalmazások',
                     'Lépj be céges Google-fiókoddal. Belépés után azokat a kimutatásokat látod, '
                     'amelyekhez jogot kaptál.')
        return

    email = current_email()
    is_admin = email in admin_emails()
    render_brand('Portál')
    head, out = st.columns([5, 1], vertical_alignment='bottom')
    name = html.escape(st.user.get('name') or email)
    head.markdown(f'<div class="pagehead"><h1>Szia, {name}!</h1>'
                  '<p>Válaszd ki, melyik alkalmazást indítod. Az alkalmazás új lapon nyílik meg.</p></div>',
                  unsafe_allow_html=True)
    with out:
        logout_button()
    st.write('')

    if st.user.get('email_verified') is False:
        st.error('Ez a Google-fiók nincs ellenőrizve, ezért nem használható.')
        return
    try:
        apps, _ = load_permissions()
        allowed = allowed_app_keys(email)
    except GuardError as exc:
        st.error(str(exc))
        return
    except Exception as exc:
        st.error(f'A jogosultságtábla most nem olvasható: {exc}')
        return
    mine = sorted([a for a in apps if a['kulcs'] in allowed], key=order_key)

    if not is_admin:
        render_tiles(mine)
        return
    tab_apps, tab_admin = st.tabs(['Alkalmazásaim', 'Jogosultságok (admin)'])
    with tab_apps:
        render_tiles(mine)
    with tab_admin:
        from admin import render_admin
        render_admin()


main()
