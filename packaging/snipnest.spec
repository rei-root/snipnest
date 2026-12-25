"""Сборка PyInstaller: один файл (по умолчанию) или каталог.

Запуск:

    SNIPNEST_LAYOUT=onefile uv run pyinstaller packaging/snipnest.spec
    SNIPNEST_LAYOUT=onedir  uv run pyinstaller packaging/snipnest.spec

Тот же spec собирает и установщик — другой точкой входа и своим именем:

    SNIPNEST_ENTRY=packaging/installer_entry.py SNIPNEST_NAME=snipnest-installer \\
        SNIPNEST_INSTALLER=1 uv run pyinstaller packaging/snipnest.spec

Переносимый Python (нужный Python-компонентам) берётся из
``build/runtime/python`` — его кладёт ``packaging/build-runtime.sh``.
"""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(SPECPATH).parent
SRC = ROOT / "src"
RUNTIME = ROOT / "build" / "runtime" / "python"
LAYOUT = os.environ.get("SNIPNEST_LAYOUT", "onefile")

#: Точка входа и имя собираемой программы.
ENTRY = Path(os.environ.get("SNIPNEST_ENTRY", str(ROOT / "packaging" / "entry.py")))
NAME = os.environ.get("SNIPNEST_NAME", "snipnest")

#: Установщик — отдельная программа: ей нужны ярлык, иконка и сведения о сборке.
IS_INSTALLER = os.environ.get("SNIPNEST_INSTALLER") == "1"

datas: list[tuple[str, str]] = []
# В один файл переносимый Python входит внутрь: больше некуда его положить.
# В каталоговой сборке его копирует скрипт сборки — рядом с программой,
# иначе он оказался бы внутри _internal и путь к нему был бы неугадаемым.
if LAYOUT == "onefile" and not IS_INSTALLER:
    if RUNTIME.is_dir():
        datas.append((str(RUNTIME), "runtime/python"))
    else:
        print("ПРЕДУПРЕЖДЕНИЕ: нет build/runtime/python — Python-компоненты нельзя будет поставить")

if IS_INSTALLER:
    build_info = os.environ.get("SNIPNEST_BUILD_INFO", "")
    if build_info and Path(build_info).is_file():
        datas.append((build_info, "."))
    datas.append((str(ROOT / "packaging" / "snipnest.desktop"), "."))

# Логотип и символ нужны и приложению (иконка окна и символ в шапке), и
# установщику (иконки в теме иконок). Векторные: PNG собираются из них.
datas.append((str(ROOT / "logo" / "snipnest.svg"), "logo"))
datas.append((str(ROOT / "logo" / "snipnest-symbolic.svg"), "logo"))

hiddenimports = [
    "keyring.backends.SecretService",
    "keyring.backends.kwallet",
    "keyring.backends.fail",
    # Яндекс.Музыка: теги с обложкой (mutagen) и расшифровка потока
    # (pycryptodome). Импорты внутри функций — Analysis их не всегда видит.
    "mutagen",
    "mutagen.id3",
    "mutagen.flac",
    "mutagen.mp4",
    "Crypto",
    "Crypto.Cipher",
    "Crypto.Cipher.AES",
    # selenium: браузер выбирается по имени в __getattr__, Analysis такого
    # импорта не видит.
    "selenium.webdriver.chrome.webdriver",
    "selenium.webdriver.chrome.service",
    "selenium.webdriver.chrome.options",
    "selenium.webdriver.common.selenium_manager",
    "selenium.webdriver.remote.webdriver",
]

# Selenium Manager — программа, которой selenium ищет и качает драйвер
# браузера. В бандле она обязана лежать рядом с пакетом selenium, иначе
# браузер не запустится. Анонимную статистику приложение выключает само:
# обёртка с --avoid-stats пишется при запуске (см. yandex_music_token).
binaries = []
try:
    import selenium

    _manager = (
        Path(selenium.__file__).parent
        / "webdriver"
        / "common"
        / "linux-x86_64"
        / "selenium-manager"
    )
    if _manager.is_file():
        binaries.append((str(_manager), "selenium/webdriver/common/linux-x86_64"))
    else:
        print("ПРЕДУПРЕЖДЕНИЕ: нет selenium-manager — браузер для токена не запустится")
except ImportError:
    print("ПРЕДУПРЕЖДЕНИЕ: selenium не установлен — токен придётся вставлять руками")

# Модули Qt, которыми приложение не пользуется: без них бандл меньше
# на десятки мегабайт.
excludes = [
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets",
    "PySide6.QtWebEngineQuick",
    "PySide6.QtQuick",
    "PySide6.QtQml",
    "PySide6.Qt3DCore",
    "PySide6.Qt3DRender",
    "PySide6.QtCharts",
    "PySide6.QtDataVisualization",
    "PySide6.QtMultimedia",
    "PySide6.QtMultimediaWidgets",
    "PySide6.QtPdf",
    "PySide6.QtPdfWidgets",
    "PySide6.QtDesigner",
    "PySide6.QtHelp",
    "PySide6.QtBluetooth",
    "PySide6.QtNfc",
    "PySide6.QtPositioning",
    "PySide6.QtSensors",
    "PySide6.QtSerialPort",
    "PySide6.QtWebChannel",
    "PySide6.QtWebSockets",
    "tkinter",
    "matplotlib",
    "numpy",
    "PIL",
    "pytest",
]

analysis = Analysis(
    [str(ENTRY)],
    pathex=[str(SRC)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
)
pyz = PYZ(analysis.pure)

if LAYOUT == "onefile":
    exe = EXE(
        pyz,
        analysis.scripts,
        analysis.binaries,
        analysis.datas,
        [],
        name=NAME,
        debug=False,
        bootloader_ignore_signals=False,
        strip=False,
        upx=False,
        console=False,
        disable_windowed_traceback=False,
        argv_emulation=False,
        target_arch=None,
        codesign_identity=None,
        entitlements_file=None,
    )
else:
    exe = EXE(
        pyz,
        analysis.scripts,
        [],
        exclude_binaries=True,
        name=NAME,
        debug=False,
        bootloader_ignore_signals=False,
        strip=False,
        upx=False,
        console=False,
        disable_windowed_traceback=False,
        argv_emulation=False,
        target_arch=None,
        codesign_identity=None,
        entitlements_file=None,
    )
    coll = COLLECT(
        exe,
        analysis.binaries,
        analysis.datas,
        strip=False,
        upx=False,
        name=NAME,
    )
