import re
from pathlib import Path

from django.conf import settings

VITE_CONFIG = Path(settings.BASE_DIR) / "vite.config.ts"

# Vite's `publicDir` defaults to "<root>/public" and is copied verbatim into
# the build output. Django's STATIC_ROOT also defaults to "<root>/public", and
# the build output is the first entry of STATICFILES_DIRS -- so leaving the
# default in place creates a feedback loop that permanently pins every static
# file to its first-ever collected version:
#
#   collectstatic -> public/
#   vite build    -> copies public/ into build/
#   build/        -> shadows froide/static/ (first STATICFILES_DIRS entry wins)
#   collectstatic -> writes the stale copy back to public/
#
# Both directories are gitignored, so the loop is invisible to `git status`
# and edits to the tracked source silently never reach the served site.
PUBLIC_DIR_RE = re.compile(r"^\s*publicDir\s*:\s*(?P<value>[^,\n]+)", re.MULTILINE)


def test_production_hashes_static_filenames():
    """Production must configure ManifestStaticFilesStorage via STORAGES.

    Django 5.1 removed STATICFILES_STORAGE. Setting the old name is silently
    ignored rather than raising, so production served unhashed filenames --
    with a 30-day CDN cache and no cache busting -- while the settings file
    read as though hashing were enabled.
    """
    from froide.settings import Production

    assert not hasattr(Production, "STATICFILES_STORAGE"), (
        "STATICFILES_STORAGE was removed in Django 5.1 and is ignored; "
        "configure the staticfiles backend through STORAGES instead."
    )
    backend = Production.STORAGES["staticfiles"]["BACKEND"]
    assert backend == (
        "django.contrib.staticfiles.storage.ManifestStaticFilesStorage"
    ), f"Production staticfiles backend is {backend}; static URLs would not be hashed."


def test_static_root_is_not_a_static_source():
    """STATIC_ROOT must not be reachable through STATICFILES_DIRS."""
    static_root = Path(settings.STATIC_ROOT).resolve()
    for source in settings.STATICFILES_DIRS:
        source = Path(source).resolve()
        assert source != static_root, (
            f"STATICFILES_DIRS entry {source} is STATIC_ROOT; collectstatic would "
            "read back its own output."
        )


def test_vite_public_dir_does_not_shadow_static_root():
    """Vite must not copy Django's STATIC_ROOT into the frontend build output."""
    match = PUBLIC_DIR_RE.search(VITE_CONFIG.read_text())
    assert match is not None, (
        f"{VITE_CONFIG.name} does not set `publicDir`, so Vite defaults to "
        f"'<root>/public' -- the same directory as STATIC_ROOT "
        f"({settings.STATIC_ROOT}). Set `publicDir: false`."
    )
    value = match.group("value").strip().rstrip(",")
    assert value == "false", (
        f"{VITE_CONFIG.name} sets `publicDir: {value}`; expected `false` so that "
        "collectstatic output is never copied into the build directory."
    )
