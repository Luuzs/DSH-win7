"""Defaults for NEW documents created by CFH's private Office libraries."""
import os
from datetime import datetime, timezone


def author():
    return os.environ.get("USERNAME") or "CFH"


def initialize(properties):
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    properties.author = author()
    properties.last_modified_by = author()
    properties.comments = ""
    properties.created = now
    properties.modified = now


def initialize_sheet(properties):
    properties.creator = author()
    properties.lastModifiedBy = author()
