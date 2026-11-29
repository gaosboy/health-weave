"""Skill-friendly Python request adapter for public application operations."""
from ..commands import handle_request


def run(ops, paths, request):
    return handle_request(ops, paths, request)
