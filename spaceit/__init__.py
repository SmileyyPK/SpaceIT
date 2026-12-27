"""SpaceIT: see what takes up your disk and clean it up. A treemap, a folder tree, file types, the largest files,
suggestions of what is no longer used, and safe cleanup of caches and temporary files."""

try:  # packaging/build.py writes this file from the version tag
    from ._build_version import VERSION as __version__
except ImportError:
    __version__ = "1.1.0"

REPO = "SpaceIT"  # github.com/SmileyyPK/<REPO>: update check
APP_NAME = "SpaceIT"  # file names in Releases
