#!/bin/bash
# Skrypt automatycznego podbijania wersji i tworzenia tagu
# Użycie: ./release.sh 0.2.0

NEW_VERSION=$1
MANIFEST_PATH="custom_components/grzewca_zadupia/manifest.json"

if [ -z "$NEW_VERSION" ]; then
  echo "❌ Podaj wersję, np.: ./release.sh 0.2.0"
  exit 1
fi

if [ ! -f "$MANIFEST_PATH" ]; then
  echo "❌ Nie znaleziono pliku $MANIFEST_PATH"
  exit 1
fi

python3 -c "
import json
with open('$MANIFEST_PATH', 'r+') as f:
    data = json.load(f)
    data['version'] = '$NEW_VERSION'
    f.seek(0)
    json.dump(data, f, indent=2)
    f.truncate()
"

git add "$MANIFEST_PATH"
git commit -m "bump: wersja v$NEW_VERSION"
git tag "v$NEW_VERSION"
git push origin main --tags

echo "🚀 Wersja v$NEW_VERSION została poprawnie oznaczona i wysłana!"
