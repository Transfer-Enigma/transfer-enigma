import asyncio
import logging

import click

from .auth import clear_token, login, store_api_key, store_token, validate_api_key
from .config import get_cli_settings
from .db_explorer import db
from .route_query import route_query
from .sheets_reader import sheets

logger = logging.getLogger(__name__)


@click.group()
def cli():
    pass


@cli.command("login")
@click.option(
    "--username",
    default=None,
    help="Admin username (defaults to ADMIN_USER from .env.cli)",
)
@click.option(
    "--password",
    default=None,
    hide_input=True,
    help="Admin password (defaults to ADMIN_PASSWORD from .env.cli)",
)
@click.option("--api-url", default=None, help="Auth API URL")
@click.option(
    "--api-key",
    default=None,
    hide_input=True,
    help="API key (defaults to API_KEY from .env.cli); cannot be combined with --username/--password",
)
def login_command(username: str | None, password: str | None, api_url: str | None, api_key: str | None):
    """Authenticate and store JWT token or API key."""
    settings = get_cli_settings()
    url = api_url or settings.AUTH_API_URL

    api_key_value = api_key or settings.API_KEY
    if api_key_value:
        if username or password:
            click.echo("Error: pass either an API key or --username/--password, not both.", err=True)
            raise click.Abort
        try:
            asyncio.run(validate_api_key(url, api_key_value))
            store_api_key(api_key_value)
            click.echo("API key stored")
        except RuntimeError as e:
            click.echo(f"Error: {e}", err=True)
            raise click.Abort from e
        return

    username = username or settings.ADMIN_USER
    password = password or settings.ADMIN_PASSWORD

    if not username or not password:
        missing = [k for k, v in [("username", username), ("password", password)] if not v]
        click.echo(
            f"Error: {' and '.join(missing)} not provided. "
            f"Set them in .env.cli or pass --{'/--'.join(missing)}.",
            err=True,
        )
        raise click.Abort

    try:
        token = asyncio.run(login(url, username, password))
        store_token(token)
        click.echo("Login successful")
    except RuntimeError as e:
        click.echo(f"Error: {e}", err=True)
        raise click.Abort from e


@cli.command("logout")
def logout_command():
    """Clear stored credentials."""
    clear_token()
    click.echo("Logged out")


cli.add_command(route_query, "route-query")
cli.add_command(sheets, "sheets")
cli.add_command(db, "db")
