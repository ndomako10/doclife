"""The git hooks that stamp a commit, in a clone's own git config, where
git runs them before pre-commit's (ADR-003)."""

import shlex
import sys
from pathlib import Path

from doclife.git import GitError, git_version, remove_config, repo_prefix, set_config
from doclife.settings import FILE_NAME

GIT_WITH_CONFIG_HOOKS = (2, 54)  # an older git ignores them without a word
# Each hook's name in git's config: when git runs it, and stamp's option.
HOOKS = {
    "doclife-stamp": ("pre-commit", "--staged"),
    "doclife-sync": ("post-commit", "--committed"),
}


def install_hooks(settings_path: Path) -> None:
    """Set the hooks up in the clone, or again as they should be now."""
    if git_version() < GIT_WITH_CONFIG_HOOKS:
        needed = ".".join(map(str, GIT_WITH_CONFIG_HOOKS))
        raise GitError(f"install needs git {needed} or newer, to run the hooks")
    root = settings_path.parent
    # -P, so a doclife folder in the repo isn't run instead
    command = [Path(sys.executable).as_posix(), "-P", "-m", "doclife", "stamp"]
    settings = repo_prefix(root) + settings_path.name  # hooks run at the top
    config = [] if settings == FILE_NAME else ["--config", settings]
    for name, (event, option) in HOOKS.items():
        set_config(root, f"hook.{name}.event", event)
        set_config(
            root, f"hook.{name}.command", shlex.join([*command, option, *config])
        )


def uninstall_hooks(folder: Path) -> None:
    """Remove the hooks from the clone folder is in, if they're there."""
    for name in HOOKS:
        remove_config(folder, f"hook.{name}")
