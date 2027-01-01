#!/usr/bin/env python3
"""Logos des modèles qui tournent en local (static/logos/model) : LobeHub Icons, licence MIT.

    python3 tools/fetch_model_logos.py

Le nom du modèle dit qui l'a fait : voir MAKERS dans static/ui/agents.js."""
import re
from pathlib import Path

from fetch_platform_logos import SAFE, fetch

OUT = Path(__file__).resolve().parent.parent / "static" / "logos" / "model"
SOURCE = "https://cdn.jsdelivr.net/npm/@lobehub/icons-static-svg@1.107.0/icons/"
# fichier : (icône, couleur des icônes d'une seule teinte)
LOGOS = {"qwen": ("qwen-color", None), "llama": ("meta-color", None), "mistral": ("mistral-color", None), "deepseek": ("deepseek-color", None),
         "gemma": ("gemma-color", None), "openai": ("openai", "#000000"), "phi": ("microsoft-color", None), "glm": ("zhipu-color", None),
         "kimi": ("kimi", "#000000"), "granite": ("ibm", "#0F62FE"), "nemotron": ("nvidia-color", None), "cohere": ("cohere-color", None),
         "minimax": ("minimax-color", None)}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for name, (icon, color) in LOGOS.items():
        svg = fetch(SOURCE + icon + ".svg")
        if SAFE.search(svg):
            raise SystemExit(f"{name} : contenu SVG refusé")
        svg = re.sub(r"<title>.*?</title>", "", svg, flags=re.S)
        svg = re.sub(r' (?:height|width|style)="[^"]*"', "", svg[:svg.index(">")]) + svg[svg.index(">"):]
        if color:
            svg = svg.replace("currentColor", color)
        (OUT / f"{name}.svg").write_text(svg.strip() + "\n")
        print("ok", name, "←", icon)


if __name__ == "__main__":
    main()
