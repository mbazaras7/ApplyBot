"""The entry point of both programs in the packaged app (see applybot.spec).

PyInstaller analyses the dependencies once and builds two .exe files from this script:
ApplyBot.exe (the desktop window, no console) and applybot-cli.exe (the command line,
e.g. `applybot-cli check`). Each one knows which it is from its own file name.
"""

import sys
from pathlib import Path

if Path(sys.executable).stem.lower() == "applybot-cli":
    from applybot.cli import app

    app()
else:
    from applybot.launcher import main

    main()
