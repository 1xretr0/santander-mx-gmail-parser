from pathlib import Path


def test_env_example_ships_no_usable_api_token():
    """A copied-but-unedited .env must fail closed (503), not run with a public token."""
    lines = (Path(__file__).parent.parent / ".env.example").read_text().splitlines()
    assert "API_TOKEN=" in lines
