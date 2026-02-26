from flask import Blueprint

events = Blueprint("events", __name__)

from . import routes  # noqa: F401, E402
