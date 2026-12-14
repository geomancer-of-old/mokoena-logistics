"""Gunicorn entry point: gunicorn wsgi:app"""
from mokoena import create_app

app = create_app()
