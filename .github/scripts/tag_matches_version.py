"""Stop a release whose tag isn't v plus the version in pyproject.toml
(ADR-004). Run from the repo's top folder: tag_matches_version.py TAG"""

import sys
import tomllib

with open("pyproject.toml", "rb") as file:
    version = tomllib.load(file)["project"]["version"]
tag = sys.argv[1]
if tag != f"v{version}":
    sys.exit(f"tag {tag} doesn't match version {version} in pyproject.toml")
