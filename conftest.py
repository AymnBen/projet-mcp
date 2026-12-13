import sys
import os

# Ajoute le dossier courant au PYTHONPATH pour que pytest trouve mcp_minio
sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))