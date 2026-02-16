"""Workaround for macOS Sequoia setting UF_HIDDEN on .pth files with
com.apple.provenance, causing Python 3.13 site.py to skip them.
Re-processes hidden .pth files so editable installs work."""
import os, sys, site

sp = os.path.join(os.path.dirname(__file__))
for name in os.listdir(sp):
    if name.endswith(".pth"):
        fullpath = os.path.join(sp, name)
        try:
            st = os.lstat(fullpath)
            if getattr(st, "st_flags", 0) & 0x8000:  # UF_HIDDEN
                with open(fullpath) as f:
                    for line in f:
                        line = line.strip()
                        if not line or line.startswith("#"):
                            continue
                        if line.startswith(("import ", "import\t")):
                            exec(line)
                        else:
                            path = os.path.abspath(os.path.join(sp, line)) if not os.path.isabs(line) else line
                            if os.path.isdir(path) and path not in sys.path:
                                sys.path.append(path)
        except OSError:
            pass
