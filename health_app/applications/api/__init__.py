"""Trusted in-process API adapter; this is not an HTTP authentication service."""
from ..commands import handle_request


def handle(ops, paths, request):
    return handle_request(ops, paths, request)
