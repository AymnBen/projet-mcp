"""Etat du chat web et audit minimal, sans exécution de commandes opérateur."""
import json
from pathlib import Path
from datetime import datetime, timezone
from uuid import uuid4
from threading import Lock
from assistant.operator_handoff import ApprovalQueue, ApprovalError
from assistant.mcp_client import ALLOWED_TOOLS

AUDIT_PATH = Path(__file__).resolve().parents[1] / 'logs' / 'assistant-web-audit.jsonl'
LOCK = Lock()
STATUSES = {'SUCCESS', 'PREVIEW_OK', 'DENIED', 'FAILED', 'HANDOFF_AUTHORIZED', 'EXPIRED', 'ERROR', 'NO_TOOL'}

class WebSession:
    def __init__(self, audit_path=None):
        self.id = uuid4().hex
        self.messages = []
        self.events = []
        self.approvals = ApprovalQueue()
        self.downloads = []
        self.command = None
        self.audit_error = False
        self.audit_path = Path(audit_path) if audit_path is not None else AUDIT_PATH

    def record(self, tool, status, server=None):
        # Aucune question, réponse, URL signée, clé ou argument dans le fichier.
        allowed = ALLOWED_TOOLS.get(server, {}) if isinstance(server, str) else {}
        if tool not in allowed:
            tool = 'unknown'
        if server not in ALLOWED_TOOLS:
            server = None
        if status not in STATUSES:
            status = 'ERROR'
        entry = {'timestamp': datetime.now(timezone.utc).isoformat(), 'session_id': self.id,
                 'server': server, 'tool': tool, 'status': status}
        self.events.append(entry)
        try:
            with LOCK:
                self.audit_path.parent.mkdir(parents=True, exist_ok=True)
                with self.audit_path.open('a', encoding='utf-8') as f:
                    f.write(json.dumps(entry, ensure_ascii=False) + '\n')
        except OSError:
            self.audit_error = True

    async def ask(self, assistant, question):
        if self.approvals.pending is not None:
            raise ApprovalError('Traitez la demande en attente avant de continuer.')
        if not isinstance(question, str) or not question.strip() or len(question) > 4000:
            raise ValueError('Question vide ou trop longue.')
        self.downloads = []
        self.command = None
        self.messages.append(('user', question.strip()))
        try:
            result = await assistant.ask(question.strip())
        except Exception:
            self.record('unknown', 'ERROR')
            self.messages.append(('assistant', 'Appel échoué. Vérifiez Ollama, les port-forwards et les tokens.'))
            return
        self.messages.append(('assistant', result['answer']))
        for entry in result['events']:
            self.record(entry['tool'], entry['status'], entry.get('server'))
        if not result['events']:
            self.record('unknown', 'NO_TOOL')
        # Les liens ne sont conservés que pour le dernier tour, en mémoire.
        self.downloads = result.get('downloads', [])
        if result.get('previews'):
            preview = result['previews'][0]
            try:
                if self.audit_error:
                    raise ApprovalError('Audit indisponible.')
                self.approvals.prepare(preview)
            except ApprovalError:
                self.record(preview.get('tool'), 'DENIED', preview.get('server'))
                self.messages.append(('assistant', 'Demande opérateur refusée. Aucune action exécutée.'))

    def resolve(self, request_id, approved):
        pending = self.approvals.pending
        if pending is None or pending.id != request_id:
            raise ApprovalError('Demande absente ou identifiant invalide.')
        server = next((s for s, tools in ALLOWED_TOOLS.items() if pending.tool in tools), None)
        self.command = None
        try:
            command = self.approvals.resolve(f'CONFIRMER {request_id}' if approved and not self.audit_error else 'NON')
        except ApprovalError:
            self.record(pending.tool, 'EXPIRED', server)
            self.messages.append(('assistant', 'Demande expirée. Refaites la simulation.'))
            return
        self.record(pending.tool, 'HANDOFF_AUTHORIZED' if command else 'DENIED', server)
        if command and not self.audit_error:
            self.command = command
            self.messages.append(('assistant', 'Transfert opérateur autorisé. Action NON exécutée.'))
        else:
            self.messages.append(('assistant', 'Demande annulée ou audit indisponible. Aucune modification.'))

    def reset(self):
        if self.approvals.pending:
            self.resolve(self.approvals.pending.id, False)
        self.messages.clear()
        self.events.clear()
        self.downloads = []
        self.command = None
