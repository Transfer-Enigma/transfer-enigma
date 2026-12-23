import os
import pathlib

value = os.environ["GOOGLE_SERVICE_ACCOUNT_JSON"]
escaped = value.replace("'", "'\\''")
with pathlib.Path(".env").open("a") as env_file:
    env_file.write(f"GOOGLE_SERVICE_ACCOUNT_JSON='{escaped}'\n")
