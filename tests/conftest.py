import os

# Every variable constants.py reads (ENV_FILE is pinned below).
CONFIG_ENV_VARS = (
    "API_TOKEN", "CREDENTIALS_PATH", "GMAIL_LABEL", "OAUTH_BIND_ADDR", "PORT", "TOKEN_PATH",
)

# Keep a developer's real .env and exported shell config out of the suite
# (must happen before constants is first imported).
os.environ["ENV_FILE"] = os.devnull
for _name in CONFIG_ENV_VARS:
    os.environ.pop(_name, None)
