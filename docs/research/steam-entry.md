# Steam entry experiment

Static audit of the original 2012 executable confirmed PE32/x86 (machine 0x14c), 21 static imports and the expected original SHA-256. Root contains EAWebkit.dll, binkw32.dll and steam_api.dll, with no discovered mods/plugins/scripts/addons directories or root INI/CFG/XML files. No supported native plugin API established. Do not replace Steam libraries or assume a system DLL import is a supported extension point.

Test the Steam launch options route first: use the existing Python environment to run steam_entry_test.py, followed by Steam's %command% placeholder. The script verifies the original executable in its parent directory and launches only that executable with the original arguments, without shell execution, waiting for its exit. It does not start the server or change executable, hosts, trust, Steam files or account settings. The user explicitly configures Steam launch options and restores them after the test. Existing launch options should be saved before replacing. Run with game and Reborn closed. Do not attempt gifts during the test.

Example launch options (replace paths for the actual install):
```
"X:\Games\Darksiders 2\Reborn\.venv\Scripts\python.exe" "X:\Games\Darksiders 2\Reborn\steam_entry_test.py" %command%
```

Steam entry compatibility is pending real Windows testing. Local fixture passed checks for expected path/hash, quoted arguments and rejection of wrong paths/hash or missing args. The game and Steam were not run in the fixture. No proof of native mods or patch-free service has been established. If successful, integration must avoid recursion (do not invoke steam://rungameid/50650 from the wrapper) and handle privileges, cleanup, process ownership and recovery carefully.

References: https://help.steampowered.com/en/faqs/view/7D01-D2DD-D75E-2955 and https://www.pcgamingwiki.com/wiki/Steam .
