"""Skill-friendly Python request adapter. A distributable Skill is not shipped yet."""
from ..commands import handle_request


def run(ops, paths, request):
    return handle_request(ops, paths, request)
