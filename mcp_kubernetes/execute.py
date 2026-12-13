import argparse
import json
import sys
from uuid import uuid4

from . import k8s_client
from .approval import request_confirmation
from .audit import log_action


ACTIONS = {
    "scale": k8s_client.scale_deployment,
    "restart": k8s_client.restart_rollout,
    "rollback": k8s_client.rollback,
}


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "action",
        choices=ACTIONS.keys()
    )

    parser.add_argument("name")
    parser.add_argument("--replicas", type=int)
    parser.add_argument("--revision", type=int)

    args = parser.parse_args()

    params = {
        "name": args.name,
        "namespace": "default"
    }

    if args.action == "scale":
        if args.replicas is None:
            parser.error("--replicas est obligatoire")

        params["replicas"] = args.replicas

    if args.action == "rollback":
        if args.revision is None:
            parser.error("--revision est obligatoire")

        params["revision"] = args.revision

    function = ACTIONS[args.action]
    request_id = str(uuid4())
    actor = "local-operator"

    # 1. Simulation obligatoire
    preview = function(**params, dry_run=True)

    print("\n=== SIMULATION ===")
    print(json.dumps(preview, indent=2))

    log_action(
        args.action, "PREVIEW_OK",
        params, actor, request_id
    )

    # 2. Terminal interactif obligatoire
    if not sys.stdin.isatty():
        log_action(
            args.action, "DENIED",
            params, actor, request_id
        )
        return

    # 3. Confirmation humaine
    if not request_confirmation(args.action, params):

        log_action(
            args.action, "DENIED",
            params, actor, request_id
        )

        print("Action annulee.")
        return

    log_action(
        args.action, "APPROVED",
        params, actor, request_id
    )

    # 4. Execution reelle
    try:

        result = function(**params, dry_run=False)

        log_action(
            args.action, "EXECUTED",
            params, actor, request_id
        )

        print(json.dumps(result, indent=2))

    except Exception:

        log_action(
            args.action, "FAILED",
            params, actor, request_id
        )

        raise


if __name__ == "__main__":
    main()