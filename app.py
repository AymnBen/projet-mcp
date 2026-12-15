"""MLOps Control Center — interface Streamlit locale; aucune écriture réelle."""
import asyncio
import os
from urllib.parse import urlsplit

import streamlit as st
import pandas as pd
from assistant.orchestrator import Assistant
from assistant.operator_handoff import ApprovalError
from assistant.web_session import WebSession
from assistant.config import settings
from assistant.dashboard import refresh_dashboard, pod_summary

st.set_page_config(page_title='MLOps | Control Center', page_icon='◈', layout='wide', initial_sidebar_state='expanded')

# CSS et HTML statiques uniquement. Ne jamais interpoler les réponses MCP ici.
st.markdown('''<style>
:root { --panel:#141e32; --line:#29364f; --muted:#9caac4; --accent:#a78bfa; }
[data-testid="stAppViewContainer"] { background: radial-gradient(ellipse at 80% 0%,#241e42 0%,#0b1120 46%); }
[data-testid="stSidebar"] { background:#10192b; border-right:1px solid #29364f; }
[data-testid="stHeader"] { background:rgba(11,17,32,.87); }
.block-container {max-width:1400px; padding-top:2rem; padding-bottom:3rem;}
[data-testid="stMetric"] {background:linear-gradient(145deg,#19243b,#131d30);border:1px solid #2b3955;border-radius:14px;padding:17px 19px;min-height:112px;}
[data-testid="stMetricLabel"] {color:#aebbd3;}
[data-testid="stMetricValue"] {font-weight:750;letter-spacing:-.055em;}
[data-testid="stMetricDelta"] {font-size:.8rem;}
[data-testid="stChatMessage"] {background:#141e32;border:1px solid #283650;border-radius:14px;padding:1rem;margin-bottom:.8rem;}
[data-testid="stChatMessage"] [data-testid="stText"] {white-space:pre-wrap;overflow-wrap:anywhere;}
[data-testid="stChatMessage"] pre {white-space:pre-wrap;overflow-wrap:anywhere;}
[data-testid="stVerticalBlockBorderWrapper"] {border-color:#29364f;border-radius:14px;}
[data-testid="stDataFrame"] {border:1px solid #29364f;border-radius:12px;overflow:hidden;}
.stTabs [data-baseweb="tab-list"] {gap:1rem;border-bottom:1px solid #29364f;}
.stTabs [data-baseweb="tab"] {height:3.15rem;padding:0 .9rem;font-weight:600;}
.stTabs [aria-selected="true"] {color:#c4b5fd;}
.stButton button,.stLinkButton a {border-radius:9px;font-weight:600;}
.stButton button[kind="primary"] {background:#7c3aed;border-color:#a78bfa;color:#fff;}
.stButton button:focus-visible,.stLinkButton a:focus-visible {outline:2px solid #c4b5fd;outline-offset:3px;}
.mc-hero {position:relative;overflow:hidden;background:linear-gradient(112deg,#19233b 8%,#241e43 70%,#332452);border:1px solid #433963;border-radius:20px;padding:26px 30px;margin-bottom:16px;}
.mc-hero::after {content:"";position:absolute;right:6%;top:-95px;width:260px;height:260px;border:1px solid #a78bfa25;border-radius:50%;box-shadow:0 0 0 25px #a78bfa0a,0 0 0 60px #a78bfa08;pointer-events:none;}
.mc-kicker {font-size:.72rem;letter-spacing:.19em;font-weight:750;color:#c4b5fd;text-transform:uppercase;margin-bottom:.6rem;}
.mc-title {font-size:clamp(1.8rem,3vw,2.75rem);font-weight:780;letter-spacing:-.055em;line-height:1.08;color:#f4f1ff;margin:0 0 .6rem;}
.mc-sub {color:#b6c2da;font-size:.95rem;margin:0;max-width:75%;line-height:1.6;}
.mc-brand {display:flex;gap:12px;align-items:center;margin:.7rem 0 1.15rem;}
.mc-logo {width:42px;height:42px;border-radius:12px;display:flex;align-items:center;justify-content:center;background:linear-gradient(135deg,#7c3aed,#a78bfa);color:#fff;font-weight:800;font-size:23px;box-shadow:0 6px 22px #7c3aed33;}
.mc-brand b {color:#f4f1ff;font-size:1.06rem;letter-spacing:-.035em;}
.mc-brand small {color:#9caac4;font-size:.73rem;display:block;letter-spacing:.05em;}
.mc-foot {color:#94a3bd;font-size:.78rem;letter-spacing:.04em;margin-top:18px;}
@media(max-width:760px){.block-container{padding-top:1rem;}.mc-hero{padding:20px;}.mc-sub{max-width:100%;}.mc-hero::after{display:none;}}
</style>''', unsafe_allow_html=True)

if 'mlops_web_session' not in st.session_state:
    st.session_state.mlops_web_session = WebSession()
if 'mlops_dashboard' not in st.session_state:
    st.session_state.mlops_dashboard = None
session = st.session_state.mlops_web_session
snapshot = st.session_state.mlops_dashboard

SERVICES = [
    ('kubernetes_read', 'Kubernetes', 'READ · 8001', 'MCP_READ_KEY'),
    ('kubernetes_write', 'Kubernetes', f"DRY-RUN · {os.getenv('MCP_WRITE_PORT', '8002')}", 'MCP_WRITE_KEY'),
    ('minio', 'MinIO', 'REGISTRY · 8003', 'MCP_MINIO_KEY'),
]

with st.sidebar:
    st.markdown('<div class="mc-brand"><div class="mc-logo">◈</div><div><b>MLOps / MCP</b><small>CONTROL CENTER</small></div></div>', unsafe_allow_html=True)
    st.caption('CLOUD & IA / ENVIRONNEMENT LOCAL')
    st.divider()
    st.markdown('**Modèle IA**')
    st.text(settings.ollama_model)
    st.caption('Synthèse : ' + ('Ollama' if os.getenv('MCP_LLM_SUMMARY') == '1' else 'locale rapide'))
    st.markdown('**Services MCP**')
    for key, name, info, env in SERVICES:
        st.write(f'**{name}** · {info}')
        st.caption('● Jeton configuré' if os.getenv(env) else '○ Jeton manquant')
    st.caption('Présence des jetons uniquement. Vérifie les connexions dans Infrastructure.')
    st.divider()
    st.info('Lecture & simulation. L’exécution réelle reste réservée à un terminal opérateur séparé.')
    if st.button('＋ Nouvelle conversation', use_container_width=True):
        session.reset()
        st.session_state.mlops_dashboard = None
        st.rerun()
    st.markdown('<div class="mc-foot">PROJET CLOUD & IA · MCP / MLOPS</div>', unsafe_allow_html=True)

st.markdown('''<div class="mc-hero"><div class="mc-kicker">MCP / Cloud infrastructure</div>
<div class="mc-title">MLOps Control Center</div>
<p class="mc-sub">Pilotez Kubernetes et votre registre de modèles MinIO en langage naturel. Explorez, simulez et validez les opérations depuis un espace de travail sécurisé.</p></div>''', unsafe_allow_html=True)

cols = st.columns(4)
cols[0].metric('Outils configurés', 13)
cols[1].metric('Lectures / appels réussis', sum(e['status']=='SUCCESS' for e in session.events))
cols[2].metric('Simulations', sum(e['status']=='PREVIEW_OK' for e in session.events))
cols[3].metric('Écritures depuis le chat', 0)
st.caption('Indicateurs de la session en cours · 13 outils configurés, disponibilité à vérifier.')
if session.audit_error:
    st.error('Audit local indisponible. Le transfert opérateur est bloqué.')

chat_tab, infra_tab, audit_tab = st.tabs(['◈  Assistant IA', '▦  Infrastructure', '≡  Journal d’audit'])
with chat_tab:
    st.subheader('Assistant MLOps')
    st.caption('Ollama · Function Calling · validation MCP')
    pending = session.approvals.pending
    example = None
    if not session.messages:
        st.markdown('**Démarrer une exploration**')
        left, right = st.columns(2)
        examples = [
            ('Voir les pods', 'Quels sont les pods disponibles ?'),
            ('Versions des modèles', 'Quelles sont les versions disponibles dans MinIO ?'),
            ('Examiner bc-api', 'Décris le déploiement bc-api'),
            ('Simuler un scaling', 'Simule le scaling de bc-api à 4 replicas'),
        ]
        for i, (label, prompt) in enumerate(examples):
            if (left if i%2==0 else right).button(label, key=f'example_{i}', disabled=pending is not None, use_container_width=True):
                example = prompt
    for role, content in session.messages:
        with st.chat_message(role):
            # Texte brut : réponses non fiables jamais injectées en HTML.
            st.text(content)
    if pending:
        with st.container(border=True):
            st.warning('Simulation uniquement. Approuver autorise le transfert, pas l’exécution. Demande valable 5 minutes.')
            st.text(f'Action : {pending.tool} | ID : {pending.id}')
            st.code(pending.command, language='powershell')
            left, right = st.columns(2)
            decision = None
            if left.button('Approuver le transfert', key=f'approve_{pending.id}', disabled=session.audit_error, type='primary', use_container_width=True):
                decision = True
            if right.button('Refuser', key=f'deny_{pending.id}', use_container_width=True):
                decision = False
            if decision is not None:
                try:
                    session.resolve(pending.id, decision)
                except ApprovalError as exc:
                    st.error(str(exc))
                else:
                    st.rerun()
    if session.command:
        st.success('Transfert autorisé — action NON exécutée.')
        st.code(session.command, language='powershell')
        st.caption('Dans un terminal opérateur séparé, exécutez cette commande. Le programme refait la simulation et demande CONFIRMER.')
    for download in session.downloads:
        url = download.get('url', '')
        try:
            parsed = urlsplit(url)
            safe = parsed.scheme in ('http','https') and parsed.hostname in ('localhost','127.0.0.1') and parsed.port == 9000 and parsed.path.startswith('/models/') and not parsed.username and not parsed.password
        except (TypeError, ValueError):
            safe = False
        if safe:
            st.caption('Lien privé temporaire du dernier appel. Ne pas partager ni conserver dans les logs.')
            st.link_button('Télécharger depuis MinIO', url)
    question = st.chat_input('Posez une question sur votre infrastructure…', max_chars=4000, disabled=pending is not None) or example
    if question:
        with st.spinner('Analyse Ollama et appel MCP…'):
            asyncio.run(session.ask(Assistant(), question))
        st.rerun()

with infra_tab:
    st.subheader('Infrastructure & modèles')
    st.caption('Namespace default · Registre models · Lecture uniquement')
    if st.button('↻ Actualiser l’infrastructure', type='primary', key='refresh_infra', disabled=session.approvals.pending is not None):
        with st.spinner('Découverte des serveurs et lecture des données MCP…'):
            st.session_state.mlops_dashboard = asyncio.run(refresh_dashboard(session))
        st.rerun()
    if snapshot is None:
        st.info('Actualisez pour obtenir les données réelles du cluster. Aucun état de connexion n’est présumé.')
    else:
        st.caption('Dernière lecture UTC : ' + snapshot['timestamp'])
        cards = st.columns(3)
        for col, (key, name, info, _) in zip(cards, SERVICES):
            with col:
                with st.container(border=True):
                    st.caption(info)
                    st.markdown(f'**{name}**')  # Constantes locales.
                    service = snapshot['servers'][key]
                    if service['status'] == 'OK':
                        st.success('Connecté · outils découverts')
                    elif service['status'] == 'PARTIAL':
                        st.warning('Connecté · outils incomplets')
                    else:
                        st.error('Indisponible')
                    st.metric('Outils autorisés détectés', service['tools'] if service['tools'] is not None else '—')
        pods = snapshot['pods']
        versions = snapshot['versions']
        summary = pod_summary(pods)
        k = st.columns(4)
        k[0].metric('Pods détectés', summary['total'] if summary else '—')
        k[1].metric('Pods Ready', summary['ready'] if summary else '—')
        k[2].metric('Running non Ready', summary['not_ready_running'] if summary else '—')
        k[3].metric('Versions ML', len(versions) if versions is not None else '—')
        a, b = st.columns([3,2])
        with a:
            st.markdown('**Répartition des pods**')
            if summary is None:
                st.warning('Lecture des pods indisponible.')
            elif summary['states']:
                rows = [{'État': label, 'Pods': count} for label, count in sorted(summary['states'].items())]
                st.bar_chart(pd.DataFrame(rows), x='État', y='Pods', color='#A78BFA', horizontal=True)
            else:
                st.info('Aucun pod.')
        with b:
            st.markdown('**Registre des versions**')
            if versions is None:
                st.warning('Lecture MinIO indisponible.')
            elif versions:
                st.dataframe([{'Version': v} for v in versions], hide_index=True, use_container_width=True)
            else:
                st.info('Aucune version disponible.')
        if pods is not None:
            st.markdown('**Inventaire Kubernetes**')
            states = sorted(summary['states'])
            selected = st.selectbox('Filtrer par état', ['Tous'] + states, key='pod_status')
            rows = [{'Pod': p.get('name', ''), 'État': p.get('status', 'Unknown'), 'Ready': p.get('ready') is True,
                     'Redémarrages': p.get('restarts', 0)} for p in pods if selected=='Tous' or p.get('status')==selected]
            st.dataframe(rows, hide_index=True, use_container_width=True)

with audit_tab:
    st.subheader('Journal des opérations')
    st.caption('Les conversations restent en mémoire de session. Le journal JSONL conserve uniquement les métadonnées des appels.')
    if session.events:
        first, second = st.columns(2)
        status = first.selectbox('Statut', ['Tous'] + sorted({e['status'] for e in session.events}), key='audit_status')
        servers = second.selectbox('Serveur', ['Tous'] + sorted({e['server'] for e in session.events if e['server']}), key='audit_server')
        rows = [e for e in reversed(session.events) if (status=='Tous' or e['status']==status) and (servers=='Tous' or e['server']==servers)]
        st.dataframe(rows, use_container_width=True, hide_index=True)
        st.caption(f'{len(rows)} événement(s) affiché(s) sur {len(session.events)}.')
    else:
        st.info('Aucun appel enregistré pour cette session.')
    st.caption('Audit persistant : logs/assistant-web-audit.jsonl')
