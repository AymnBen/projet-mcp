"""Transfert d'une simulation vers l'opérateur, sans exécution ni accès WRITE."""
from dataclasses import dataclass
from secrets import token_hex
from time import monotonic

from assistant.mcp_client import MCPClient, MCPClientError, is_preview


class ApprovalError(ValueError):
    pass


@dataclass(frozen=True)
class PendingApproval:
    id: str
    tool: str
    command: str
    expires_at: float


class ApprovalQueue:
    """Une seule demande en attente par session, durée maximale de cinq minutes."""
    def __init__(self):
        self.pending = None

    def prepare(self, preview):
        self.pending = None
        try:
            server, tool = preview['server'], preview['tool']
            if not is_preview(server, tool):
                raise ApprovalError('Outil non autorisé pour une approbation.')
            args = MCPClient(server)._validate_tool(tool, preview['arguments'])
            data = preview['data']
            if not isinstance(data, dict) or data.get('dry_run') is not True:
                raise ApprovalError('Simulation réussie obligatoire.')
            if server == 'kubernetes_write':
                name = args['name']
                if data.get('deployment') != name:
                    raise ApprovalError('Simulation incohérente.')
                if tool == 'scale_deployment':
                    n = args['replicas']
                    if type(data.get('replicas')) is not int or data['replicas'] != n:
                        raise ApprovalError('Simulation incohérente.')
                    command = f'uv run python -m mcp_kubernetes.execute scale {name} --replicas {n}'
                elif tool == 'restart_rollout':
                    command = f'uv run python -m mcp_kubernetes.execute restart {name}'
                elif tool == 'rollback':
                    revision = args['revision']
                    if type(data.get('revision')) is not int or data['revision'] != revision:
                        raise ApprovalError('Simulation incohérente.')
                    command = f'uv run python -m mcp_kubernetes.execute rollback {name} --revision {revision}'
                else:
                    raise ApprovalError('Action inconnue.')
            elif server == 'minio' and tool == 'promote_model':
                source, target = args['source_version'], args['target_version']
                if data.get('source_version') != source or data.get('target_version') != target:
                    raise ApprovalError('Simulation incohérente.')
                command = f'uv run python -m mcp_minio.execute {source} {target}'
            else:
                raise ApprovalError('Action inconnue.')
        except (KeyError, TypeError, MCPClientError) as error:
            raise ApprovalError('Simulation ou arguments invalides.') from None
        self.pending = PendingApproval(token_hex(4), tool, command, monotonic() + 300)
        return self.pending

    def resolve(self, answer):
        """Consomme la demande. Ne lance jamais la commande retournée."""
        request, self.pending = self.pending, None
        if request is None:
            raise ApprovalError('Aucune demande en attente.')
        if monotonic() >= request.expires_at:
            raise ApprovalError('Demande expirée : refaire la simulation.')
        if answer != f'CONFIRMER {request.id}':
            return None
        return request.command

    def cancel(self):
        self.pending = None
