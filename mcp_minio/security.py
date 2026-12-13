import logging
import re

# Configuration de l'audit log
log_file = "audit.log"
logging.basicConfig(
    filename=log_file,
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    encoding='utf-8'
)

def log_action(action: str, status: str, details: str = ""):
    logging.info(f"Action: {action} | Status: {status} | Details: {details}")

def validate_bucket_name(bucket_name: str) -> bool:
    if not re.match(r'^[a-z0-9][a-z0-9\.\-]{1,61}[a-z0-9]$', bucket_name):
        raise ValueError(f"Nom de bucket invalide : {bucket_name}")
    return True

def validate_object_path(path: str) -> bool:
    if ".." in path or path.startswith("/"):
        raise ValueError(f"Chemin d'objet invalide : {path}")
    return True