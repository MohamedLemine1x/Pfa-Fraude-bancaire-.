#!/bin/bash
# Script d'installation des données PaySim
# Prérequis : pip install kaggle

set -e

PROJECT_DIR="$(cd "$(dirname "$0")" && pwd)"
DATA_DIR="$PROJECT_DIR/data/raw"

echo "=== Installation des données PaySim ==="
echo "Répertoire cible : $DATA_DIR"

# Vérifier si kaggle est installé
if ! command -v kaggle &> /dev/null; then
    echo "Installation du package kaggle..."
    pip install kaggle
fi

# Vérifier la clé API Kaggle
if [ ! -f "$HOME/.kaggle/kaggle.json" ]; then
    echo ""
    echo "ERREUR : Clé API Kaggle introuvable."
    echo "Pour obtenir votre clé :"
    echo "  1. Allez sur https://www.kaggle.com/settings"
    echo "  2. Section 'API' → 'Create New Token'"
    echo "  3. Placez le fichier kaggle.json dans ~/.kaggle/"
    echo "  4. chmod 600 ~/.kaggle/kaggle.json"
    exit 1
fi

chmod 600 "$HOME/.kaggle/kaggle.json"

echo "Téléchargement du dataset PaySim..."
kaggle datasets download -d mtalaltariq/paysim-data -p "$DATA_DIR" --unzip

echo ""
echo "Contenu téléchargé :"
ls -lh "$DATA_DIR"

echo ""
echo "=== Données installées avec succès ==="
