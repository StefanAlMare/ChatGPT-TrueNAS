"""Launch/credential diagnostics around the unchanged transfer operations."""
from __future__ import annotations
import os
from pathlib import Path
import sys
import traceback
from startup_health import Health, configured_account, SERVICE


def main() -> None:
    if sys.argv[1:] != ["run"]:
        import chatgpt_drop
        chatgpt_drop.main()
        return
    health = Health(Path.home() / "Library/Application Support/chatgpt-drop",
                    os.environ["CHATGPT_DROP_STARTUP_TOKEN"])
    health.publish("PYTHON_STARTED")
    try:
        import chatgpt_drop as engine
        engine.setup_logging()
        config = engine.Config.load()
        account = configured_account(engine.cfg_path())
        if (config.username != account or account != os.environ.get("CHATGPT_DROP_SMB_ACCOUNT")
                or engine.SERVICE != SERVICE):
            health.publish("CORE_START_FAILED", error="CONFIG_ACCOUNT_CHANGED")
            raise SystemExit(78)
        # Same service/account as the engine. Never creates, updates or deletes a credential.
        try:
            password = engine.keyring.get_password(engine.SERVICE, config.username)
        except Exception as error:
            health.publish("CORE_START_FAILED", error="CREDENTIAL_UNAVAILABLE_" + type(error).__name__)
            raise SystemExit(78)
        if not password:
            health.publish("CREDENTIAL_NOT_FOUND")
            raise SystemExit(77)
        del password
        health.publish("CREDENTIAL_AVAILABLE")
        engine.run(config, startup_ready=health.ready)
    except SystemExit:
        raise
    except BaseException as error:
        health.publish("CORE_EXITED", error=type(error).__name__)
        traceback.print_exc()
        raise
    else:
        health.publish("CORE_EXITED", exit_status=0)


if __name__ == "__main__":
    main()
