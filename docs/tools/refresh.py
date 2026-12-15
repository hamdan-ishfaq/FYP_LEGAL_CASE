"""Open each .docx in LibreOffice, rebuild its table of contents, save it and a PDF.
Run with the system Python (it has `uno`):  /usr/bin/python3 docs/tools/refresh.py FILE..."""

import os
import subprocess
import sys
import tempfile
import time

import uno
from com.sun.star.beans import PropertyValue


def prop(name, value):
    p = PropertyValue()
    p.Name, p.Value = name, value
    return p


def main(paths):
    profile = tempfile.mkdtemp()
    office = subprocess.Popen(
        ["soffice", "--headless", "--norestore", f"-env:UserInstallation=file://{profile}",
         "--accept=pipe,name=fstdocs;urp;"], stdout=subprocess.DEVNULL)
    try:
        local = uno.getComponentContext()
        resolver = local.ServiceManager.createInstanceWithContext(
            "com.sun.star.bridge.UnoUrlResolver", local)
        for _ in range(60):
            try:
                ctx = resolver.resolve("uno:pipe,name=fstdocs;urp;StarOffice.ComponentContext")
                break
            except Exception:  # noqa: BLE001 - not up yet
                time.sleep(0.5)
        desktop = ctx.ServiceManager.createInstanceWithContext("com.sun.star.frame.Desktop", ctx)
        for path in paths:
            url = uno.systemPathToFileUrl(os.path.abspath(path))
            doc = desktop.loadComponentFromURL(url, "_blank", 0, (prop("Hidden", True),))
            indexes = doc.getDocumentIndexes()
            for _ in range(2):  # the second pass gets page numbers right
                for i in range(indexes.getCount()):
                    indexes.getByIndex(i).update()
            doc.storeToURL(url, (prop("FilterName", "MS Word 2007 XML"),))
            doc.storeToURL(url.rsplit(".", 1)[0] + ".pdf",
                           (prop("FilterName", "writer_pdf_Export"),))
            print(os.path.basename(path), "contents:", indexes.getCount())
            doc.close(True)
    finally:
        office.terminate()


if __name__ == "__main__":
    main(sys.argv[1:])
