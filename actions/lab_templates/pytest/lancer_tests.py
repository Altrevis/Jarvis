"""Lance les tests du labo avec pytest (▶ sur ce fichier)."""
import sys

import pytest

# -q : une ligne par fichier ; -p no:cacheprovider : pas de dossier .pytest_cache.
sys.exit(pytest.main(["-q", "-p", "no:cacheprovider"]))
