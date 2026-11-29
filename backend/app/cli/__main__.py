"""Allow ``python -m app.cli`` to invoke the Typer application."""

from app.cli.main import app

if __name__ == "__main__":
    app()
