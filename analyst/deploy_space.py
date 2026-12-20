"""Publie l'analyste sur Hugging Face Spaces (appelé par GitHub Actions).

Le Space s'appelle <utilisateur>/pulse-analyst. La clé Gemini est copiée du secret
GitHub vers le secret du Space : elle n'apparaît jamais dans le code.
"""
import os
from pathlib import Path

from huggingface_hub import HfApi

api = HfApi(token=os.environ["HF_TOKEN"])
space = f"{api.whoami()['name']}/pulse-analyst"
api.create_repo(space, repo_type="space", space_sdk="docker", exist_ok=True)
if os.getenv("GEMINI_API_KEY"):
    api.add_space_secret(space, "GEMINI_API_KEY", os.environ["GEMINI_API_KEY"])
api.upload_folder(
    repo_id=space, repo_type="space", folder_path=str(Path(__file__).parent),
    ignore_patterns=["__pycache__/*", "*.pyc", "deploy_space.py"],
    commit_message="Mise à jour depuis github.com/raskel00/pulse",
)
print(f"https://huggingface.co/spaces/{space}")
