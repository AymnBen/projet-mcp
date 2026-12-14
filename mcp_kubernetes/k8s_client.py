from datetime import datetime, timezone
from functools import lru_cache
from copy import deepcopy
import os
from kubernetes import client, config


# ==========================================
# 1. Connexion Kubernetes
# ==========================================

@lru_cache(maxsize=2)
def get_clients(access_level="read"):

    if access_level not in ("read", "write"):
        raise ValueError("Niveau d'acces invalide")

        # Connexion depuis un pod Kubernetes
    if os.getenv("KUBERNETES_SERVICE_HOST"):

        role = os.getenv("MCP_K8S_ROLE")

        if role != access_level:
            raise PermissionError(
                "Niveau d'acces non autorise"
            )

        configuration = client.Configuration()

        config.load_incluster_config(
            client_configuration=configuration
        )

        api_client = client.ApiClient(configuration)

        return (
            client.CoreV1Api(api_client),
            client.AppsV1Api(api_client)
        )

    token = os.getenv(
        f"K8S_{access_level.upper()}_TOKEN"
    )

    server = os.getenv("K8S_SERVER")
    ca_data = os.getenv("K8S_CA_DATA")

    if not token or not server or not ca_data:
        raise RuntimeError(
            "Configuration Kubernetes manquante"
        )

    kubeconfig = {
        "apiVersion": "v1",
        "kind": "Config",
        "clusters": [{
            "name": "minikube",
            "cluster": {
                "server": server,
                "certificate-authority-data": ca_data
            }
        }],
        "users": [{
            "name": "mcp-user",
            "user": {
                "token": token
            }
        }],
        "contexts": [{
            "name": "mcp",
            "context": {
                "cluster": "minikube",
                "user": "mcp-user",
                "namespace": "default"
            }
        }],
        "current-context": "mcp"
    }

    api_client = config.new_client_from_config_dict(
        kubeconfig,
        persist_config=False
    )

    return (
        client.CoreV1Api(api_client),
        client.AppsV1Api(api_client)
    )
# ==========================================
# 2. Lister les pods
# ==========================================

def list_pods(namespace="default"):
    v1, apps = get_clients()

    pods = v1.list_namespaced_pod(namespace)
    results = []

    for pod in pods.items:
        containers = pod.status.container_statuses or []

        reasons = [
            c.state.waiting.reason
            for c in containers
            if c.state and c.state.waiting
            and c.state.waiting.reason
        ]

        results.append({
            "name": pod.metadata.name,
            "namespace": pod.metadata.namespace,
            "status": pod.status.phase,
            "ready": any(
                c.type == "Ready" and c.status == "True"
                for c in (pod.status.conditions or [])
            ),
            "restarts": sum(
                c.restart_count for c in containers
            ),
            "errors": reasons
        })

    return results


# ==========================================
# 3. Decrire un Deployment
# ==========================================

def describe_deployment(name, namespace="default"):
    v1, apps = get_clients()

    deployment = apps.read_namespaced_deployment(
        name=name,
        namespace=namespace
    )

    return {
        "name": deployment.metadata.name,
        "namespace": namespace,
        "replicas": deployment.spec.replicas,
        "ready_replicas": deployment.status.ready_replicas or 0,
        "available_replicas": deployment.status.available_replicas or 0,
        "images": [
            c.image
            for c in deployment.spec.template.spec.containers
        ]
    }


# ==========================================
# 4. Consulter les logs
# ==========================================

def get_logs(pod_name, namespace="default",
             tail_lines=50, container=None):

    if not 1 <= tail_lines <= 200:
        raise ValueError("tail_lines doit etre entre 1 et 200")

    v1, apps = get_clients()

    return v1.read_namespaced_pod_log(
        name=pod_name,
        namespace=namespace,
        container=container,
        tail_lines=tail_lines,
        limit_bytes=16000
    )


# ==========================================
# 5. Consulter les evenements
# ==========================================

def get_events(namespace="default"):
    v1, apps = get_clients()

    events = v1.list_namespaced_event(namespace)

    return [
        {
            "object": event.involved_object.name,
            "type": event.type,
            "reason": event.reason,
            "message": event.message
        }
        for event in events.items
    ]


# ==========================================
# 6. Scaling - DRY RUN
# ==========================================

def scale_deployment(name, replicas, namespace="default", *, dry_run=True):

    if not 0 <= replicas <= 10:
        raise ValueError("Nombre de replicas invalide")

    v1, apps = get_clients("write")

    result = apps.patch_namespaced_deployment_scale(
        name=name,
        namespace=namespace,
        body={"spec": {"replicas": replicas}},
        dry_run="All" if dry_run else None
    )

    return {
        "deployment": name,
        "replicas": result.spec.replicas,
        "dry_run": dry_run,
        "message": "Scaling simule" if dry_run else "Scaling execute"
    }

# ==========================================
# 7. Restart - DRY RUN
# ==========================================

def restart_rollout(name, namespace="default", *, dry_run=True):
    v1, apps = get_clients("write")

    timestamp = datetime.now(timezone.utc).isoformat()

    body = {
        "spec": {
            "template": {
                "metadata": {
                    "annotations": {
                        "kubectl.kubernetes.io/restartedAt": timestamp
                    }
                }
            }
        }
    }

    apps.patch_namespaced_deployment(
        name=name,
        namespace=namespace,
        body=body,
        dry_run="All" if dry_run else None
    )

    return {
        "deployment": name,
        "dry_run": dry_run,
        "message": "Redemarrage simule" if dry_run else "Redemarrage demande"
    }


# ==========================================
# 8. Rollback - DRY RUN
# ==========================================

def rollback(name, revision, namespace="default", *, dry_run=True):

    if revision < 1:
        raise ValueError("Revision invalide")

    v1, apps = get_clients("write")

    deployment = apps.read_namespaced_deployment(
        name=name,
        namespace=namespace
    )

    replica_sets = apps.list_namespaced_replica_set(
        namespace=namespace
    )

    for rs in replica_sets.items:

        owners = rs.metadata.owner_references or []

        owned = any(
            owner.uid == deployment.metadata.uid
            for owner in owners
        )

        annotations = rs.metadata.annotations or {}

        rs_revision = annotations.get(
            "deployment.kubernetes.io/revision"
        )

        if owned and rs_revision == str(revision):

            template = deepcopy(rs.spec.template)

            if template.metadata.labels:
                template.metadata.labels.pop(
                    "pod-template-hash", None
                )

            deployment.spec.template = template

            apps.replace_namespaced_deployment(
                name=name,
                namespace=namespace,
                body=deployment,
                dry_run="All" if dry_run else None
            )

            return {
                "deployment": name,
                "revision": revision,
                "dry_run": dry_run,
                "message": "Rollback simule" if dry_run else "Rollback demande"
            }

    raise ValueError("Revision introuvable")


# ==========================================
# Test local
# ==========================================

if __name__ == "__main__":
    for pod in list_pods():
        print(pod)