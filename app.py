"""Lancer : uv run streamlit run app.py --server.address 127.0.0.1"""
import asyncio
import os
from urllib.parse import urlsplit
import streamlit as st
from assistant.orchestrator import Assistant
from assistant.operator_handoff import ApprovalError
from assistant.web_session import WebSession
from assistant.config import settings

st.set_page_config(page_title='MLOps AI Assistant', page_icon='⚙️', layout='wide')
if 'mlops_web_session' not in st.session_state:
    st.session_state.mlops_web_session = WebSession()
session = st.session_state.mlops_web_session

with st.sidebar:
    st.title('MLOps / MCP')
    st.caption('Projet Cloud & IA · Kubernetes + MinIO')
    st.subheader('Configuration')
    st.text(f'Modèle : {settings.ollama_model}')
    st.caption('Synthèse : ' + ('Ollama' if os.getenv('MCP_LLM_SUMMARY') == '1' else 'locale rapide'))
    st.markdown('**Endpoints configurés**')
    for name, port, env in [('Kubernetes READ',8001,'MCP_READ_KEY'),('Kubernetes WRITE',8002,'MCP_WRITE_KEY'),('MinIO MCP',8003,'MCP_MINIO_KEY')]:
        st.text(f'{name} · {port}')
        st.caption('Jeton configuré' if os.getenv(env) else 'Jeton manquant')
    st.caption('Configuration uniquement, pas un test de disponibilité.')
    st.divider()
    st.info('Lecture et simulation uniquement. Les modifications réelles nécessitent un opérateur séparé.')
    if st.button('Nouvelle conversation', use_container_width=True):
        session.reset()
        st.rerun()

st.title('MLOps AI Assistant')
st.caption('Administration en langage naturel · Ollama · Model Context Protocol')
cols = st.columns(4)
cols[0].metric('Outils configurés', '13')
cols[1].metric('Appels réussis', sum(e['status']=='SUCCESS' for e in session.events))
cols[2].metric('Simulations', sum(e['status']=='PREVIEW_OK' for e in session.events))
cols[3].metric('Modifications exécutées ici', '0')
if session.audit_error:
    st.error('Audit local indisponible. Le transfert opérateur est bloqué.')
chat_tab, audit_tab = st.tabs(['Conversation', 'Historique des outils'])
with chat_tab:
    if not session.messages:
        st.info('Exemples : Quels sont les pods disponibles ? · Quelles versions de modèles sont disponibles ? · Simule le scaling de bc-api à 4 replicas.')
    for role, content in session.messages:
        with st.chat_message(role):
            # Texte brut : pas de HTML ni de liens issus de données non fiables.
            st.text(content)
    pending = session.approvals.pending
    if pending:
        st.warning('Simulation uniquement. Approuver autorise le transfert, pas l’exécution. Demande valable 5 minutes.')
        st.text(f'Action : {pending.tool} | ID : {pending.id}')
        # La commande exacte est visible avant le consentement.
        st.code(pending.command, language='powershell')
        left, right = st.columns(2)
        decision = None
        if left.button('Approuver le transfert', key=f'approve_{pending.id}', disabled=session.audit_error, use_container_width=True):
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
    question = st.chat_input('Posez une question MLOps…', max_chars=4000, disabled=pending is not None)
    if question:
        with st.spinner('Analyse Ollama et appel MCP…'):
            asyncio.run(session.ask(Assistant(), question))
        st.rerun()
with audit_tab:
    st.subheader('Journal de la session')
    st.caption('Historique des appels et validations. Le fichier JSONL local conserve uniquement les métadonnées; les conversations restent en mémoire de session.')
    if session.events:
        st.dataframe(list(reversed(session.events)), use_container_width=True, hide_index=True)
    else:
        st.info('Aucun appel enregistré pour cette session.')
    st.caption('Audit persistant : logs/assistant-web-audit.jsonl')
