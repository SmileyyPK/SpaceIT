<p align="center">
  <img src="assets/icon.svg" width="128" height="128" alt="SpaceIT icon">
</p>

<h1 align="center">SpaceIT</h1>

<p align="center">
  <b>See what takes up your disk, and clean it up. For Windows and macOS.</b><br>
  A map of the whole disk like in WinDirStat, with a fresh look, the largest files, a safe cleanup of caches
  and suggestions of what you no longer use.
</p>

<p align="center">
  <a href="https://github.com/SmileyyPK/SpaceIT/releases/latest"><img src="https://img.shields.io/github/v/release/SmileyyPK/SpaceIT?label=release&color=ff2a3d" alt="Latest release"></a>
  <img src="https://img.shields.io/badge/Windows-10%20%7C%2011-0078D6?logo=windows&logoColor=white" alt="Windows 10 and 11">
  <img src="https://img.shields.io/badge/macOS-12%2B-111?logo=apple" alt="macOS 12+">
  <img src="https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white" alt="Python">
  <img src="https://img.shields.io/badge/PySide6-Qt%206-41CD52?logo=qt&logoColor=white" alt="PySide6">
  <img src="https://img.shields.io/badge/internet-not%20needed-2ea043" alt="Works offline">
  <a href="https://github.com/SmileyyPK/SpaceIT/actions/workflows/tests.yml"><img src="https://github.com/SmileyyPK/SpaceIT/actions/workflows/tests.yml/badge.svg" alt="Tests"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue" alt="MIT license"></a>
</p>

<p align="center">
  <a href="https://smileyypk.github.io/"><b>smileyypk.github.io</b></a> · all my apps in one place
</p>

---

![The disk map: folder tree, file types and the treemap](docs/map.jpg)

<p align="center"><sub>The screenshots show an invented disk.</sub></p>

## At a glance

| Section | What it does |
|---|---|
| **Disk map** | Every file is a tile: the bigger the file, the bigger the tile, and the colour is its type. Next to it a folder tree with sizes and shares. |
| **Largest files** | The 300 biggest files, by type, with search. Select and move to the Bin. |
| **Cleanup** | Temporary files, browser, game and app caches, crash reports and the Bin, each with its size. |
| **Suggestions** | Programs you haven't started and folders nobody has used for a month, three months, half a year, a year or two. |

SpaceIT only reads names and sizes until you decide to remove something, and it asks before every removal. The
interface is in English by default, Polish is one click away in Settings.

## Table of contents

- [Features](#-features)
- [Download](#-download)
- [First launch](#first-launch)
- [How to use](#how-to-use)
  - [The disk map](#the-disk-map)
  - [Largest files](#largest-files)
  - [Cleanup](#cleanup)
  - [Suggestions](#suggestions)
  - [Bin or for good](#bin-or-for-good)
- [Keyboard shortcuts](#keyboard-shortcuts)
- [Settings](#settings)
- [How sizes are counted](#how-sizes-are-counted)
- [Privacy and security](#privacy-and-security)
- [Troubleshooting](#troubleshooting)
- [Build from source](#build-from-source)
- [Architecture](#architecture)
- [Releasing a new version](#releasing-a-new-version)
- [Uninstall](#uninstall)
- [License](#license)

## ✨ Features

**Finding what is big**

- 🗺️ **A map of the whole disk.** Big files stand out right away, however deep they are hidden.
- 🌳 **Folder tree** with size, share of the parent folder, number of files and date. Click a column to sort.
- 🎨 **Ten file types, ten colours.** Click a type to light up only its files on the map.
- 🔍 **Zoom.** Double-click a folder on the map to go inside; the path above the map leads back.
- 🔗 **Map and tree work together.** Select in one and it is selected in the other.
- ⚡ **Fast.** Several folders are read at once: a disk with a million files took about 25 seconds on a test PC with an SSD.
  The first scan after starting the computer takes longer.

**Cleaning up**

- 🗑️ **To the Bin** by default, so files you remove can be restored.
- 🔥 **Or for good.** Shift+Delete (⌥⌘⌫ on a Mac) skips the Bin and frees the space right away.
- 💡 **Suggestions** based on when a program was last started and a folder last used.
- 🧹 **Safe cleanup** of things programs create again by themselves, with the size of each before you start.
- 🛡️ **Protected places.** Windows or macOS folders, whole disks and your home folder can't be removed.
- ✋ **Always asks first,** and Cancel is the default button.

**Comfort**

- 📂 **Any disk or folder.** Pick a disk, choose a folder or drop it on the window.
- 🌐 **English or Polish.** The change applies immediately.
- 🔔 **Update notice.** At launch the app checks GitHub for a new version and shows a bar with an **Update now**
  button: SpaceIT downloads it, checks it, replaces itself and opens again.
- 🌑 **Black-and-red look** like the website [smileyypk.github.io](https://smileyypk.github.io).

## 📥 Download

The ready app is in [Releases](https://github.com/SmileyyPK/SpaceIT/releases/latest):

| System | File |
|---|---|
| Windows 10 and 11 (64-bit) | [SpaceIT-Windows.exe](https://github.com/SmileyyPK/SpaceIT/releases/latest/download/SpaceIT-Windows.exe) |
| macOS 12 or newer, Apple Silicon (M1 and later) | [SpaceIT-macOS-AppleSilicon.zip](https://github.com/SmileyyPK/SpaceIT/releases/latest/download/SpaceIT-macOS-AppleSilicon.zip) |
| macOS 12 or newer, Intel | [SpaceIT-macOS-Intel.zip](https://github.com/SmileyyPK/SpaceIT/releases/latest/download/SpaceIT-macOS-Intel.zip) |

**Windows:** download `SpaceIT-Windows.exe` and run it. It is a single file with no installer.

**macOS:** unzip the file, drag `SpaceIT.app` to **Applications** and launch it.

## First launch

**Windows.** The program is not signed with a paid certificate, so Windows may show a blue
**“Windows protected your PC”** window. Click **More info → Run anyway**.

**macOS.** The app is not signed with a paid Apple certificate, so the first time macOS won't open it. Go to
**System Settings → Privacy & Security**, scroll down and click **Open Anyway**. macOS then asks for access to
folders such as Documents and Downloads. To see the whole disk, turn on **SpaceIT** in
**Privacy & Security → Full Disk Access**.

## How to use

### The disk map

1. Pick a disk, or a folder with **Choose a folder…**.
2. Wait for the scan. You can cancel it at any moment.
3. Look for the biggest tiles, or go down the tree, which starts with the biggest folder.

| Action | What it does |
|---|---|
| **Click a tile** | selects the file on the map and in the tree |
| **Double-click a tile** | goes one folder deeper towards that file |
| **Path above the map** | goes back to any folder above |
| **Right-click** | open, show in Explorer or Finder, zoom in, copy the path, move to the Bin, delete permanently |
| **Click a file type** | highlights it on the map; a second click turns it off |

Programs and scripts are not started from the map: **Open** shows them in their folder instead.

![Files of one type highlighted on the map](docs/highlight.jpg)

### Largest files

The biggest files of the last scan. Choose a type, search by name or folder, select one or more (Ctrl or Shift) and
click **Move to Bin** or **Delete permanently**. Double-click shows the file on the map.

![Largest files](docs/files.jpg)

> Moving to the Bin doesn't free the space yet. It is freed when you empty the Bin, for example in **Cleanup**.

### Cleanup

![Cleanup](docs/cleanup.jpg)

| Item | What is deleted | Ticked at first |
|---|---|:---:|
| **Temporary files** | files in the temporary folders that nothing has touched for 7 days (macOS: `~/Library/Caches`) | ✓ |
| **Browser caches** | caches of Chrome, Edge, Brave and Firefox; passwords, history and tabs stay (Windows) | ✓ |
| **Graphics card cache** | compiled shaders of DirectX, NVIDIA and AMD (Windows) | ✓ |
| **Discord and Slack cache** | downloaded pictures and scripts; you stay signed in (Windows) | ✓ |
| **Crash reports and logs** | memory dumps and error reports (macOS: logs older than 7 days) | ✓ |
| **Developer caches** | pip, npm and Yarn, on a Mac npm and Xcode's DerivedData | – |
| **Bin** | everything in the Bin | – |

Only items found on your computer are listed. Point at one to see its folders.

**Cleanup deletes for good**, because moving a cache to the Bin would free nothing. That's why it works only in the
folders above, never follows links to other places and skips files that are in use.

### Suggestions

![Suggestions: unused programs and folders](docs/suggestions.jpg)

Choose how long something must have been unused: a month, 3 months (the default), 6 months, a year or 2 years. The
biggest items are first. Nothing is ticked or removed for you.

| | Where the date comes from | What you can do |
|---|---|---|
| **Programs** | the last start remembered by Windows, by Steam for its games, or by macOS | **Uninstall** opens the program's own uninstaller; on a Mac the app goes to the Bin |
| **Folders** (50 MB or more, after a scan) | the last time any file inside was changed or opened | show on the map, move to the Bin, delete permanently |

- **Programs without a known last start are not listed,** only counted above the table. On Windows these are for
  example games started by a launcher other than Steam. Programs that are running now are left out, too.
- **Read by a program is not used.** When most files of a folder were last read on one day, that was an antivirus, a
  backup or thumbnails, so that day doesn't count. The same happens when you open a whole folder of films once.
- **Not suggested:** system folders, `Program Files`, `AppData` or `Library`, folders of installed programs, folders
  with a dot in front (`.cargo`), and single parts of a program that is still in use.

A date is only a hint: a folder with old family photos is unused, too. Check before you remove anything.

### Bin or for good

| | Shortcut | Restore? | Space is free |
|---|:---:|:---:|---|
| **Move to Bin** | **Delete** (Mac: **⌘⌫**) | yes | after the Bin is emptied |
| **Delete permanently** | **Shift+Delete** (Mac: **⌥⌘⌫**) | **no** | right away |

Both are also in the right-click menu, both ask first, and both refuse the [protected places](#privacy-and-security).
Deleting for good never follows links: the link goes, what it points to stays. A file in use is left where it is and
the rest of the folder is deleted.

## Keyboard shortcuts

On a Mac use ⌘ instead of Ctrl.

| Action | Shortcut |
|---|:---:|
| Disk map, Largest files, Cleanup, Suggestions | **Ctrl+1**, **Ctrl+2**, **Ctrl+3**, **Ctrl+4** |
| Settings | **Ctrl+,** |
| Choose a folder | **Ctrl+O** |
| Scan again | **F5** |
| Search the largest files | **Ctrl+F** |
| Move the selection to the Bin | **Delete** (Mac: **⌘⌫**) |
| Delete the selection permanently | **Shift+Delete** (Mac: **⌥⌘⌫**) |
| One folder up on the map | **Backspace** or the mouse's back button |

## Settings

| Setting | Default | Description |
|---|:---:|---|
| Language | English | **English** or **Polski**; applies immediately |
| Folder names on the map | on | a small header above the bigger folders |
| Shaded tiles | on | soft light on every tile, like in WinDirStat; off: flat colours |

**Started from [SmileyyHub](https://github.com/SmileyyPK/SmileyyHub).** SpaceIT understands the hub's options:
`--language en|pl` (saved like the **Language** switch) and `--settings` (opens Settings right after start).
A folder can be given too: `SpaceIT-Windows.exe D:\Games` scans it right away.

## How sizes are counted

| Case | How SpaceIT counts it |
|---|---|
| Compressed and sparse files (virtual disks, some games) | what they really take on the disk |
| OneDrive files kept only in the cloud | 0, because they take no space |
| Links and junctions | skipped; the files are counted where they really are |
| Hard links | on a Mac once; on Windows each time, so `Windows\WinSxS` looks bigger than it is |
| Folders without access | skipped; their number is shown above the tree |

That's why the total can differ a little from what the system shows for the disk.

## Privacy and security

- 🌐 **The only connection: the update check.** One request to `api.github.com` for the latest release, without any
  of your data. Turn it off with the environment variable `SMILEYY_NO_UPDATE_CHECK=1`.
- 📄 **Files are not opened.** The scan reads names, sizes and dates. The result lives in memory and disappears when
  you close the app.
- 🛡️ **What can't be removed:** whole disks, the system folder with everything in it, the main folders such as
  `Program Files`, `Users` and `AppData`, your home folder and its Desktop, Documents, Downloads, Pictures, Music
  and Videos (you can remove what is inside them).
- ⚠️ **Too big for the Bin?** On Windows the system then asks whether to delete the file for good. Nothing is deleted
  silently.
- 🕒 **Suggestions stay here, too.** The list of programs and their last starts is read when you open the tab, kept in
  memory and never sent anywhere.
- 🔐 **No admin rights** are needed.
- 📂 **Settings** are stored in `%APPDATA%\SpaceIT\settings.json` on Windows and in
  `~/Library/Application Support/SpaceIT/settings.json` on a Mac.

## Troubleshooting

<details>
<summary><b>I moved files to the Bin, but there is no more free space</b></summary>

The Bin still keeps them. Empty it in **Cleanup → Bin** or in the system.
</details>

<details>
<summary><b>“Folders without access” above the tree</b></summary>

Some system folders can be read only by the system. On Windows you can run SpaceIT as administrator to see more of
them; on a Mac turn on **Full Disk Access** for SpaceIT.
</details>

<details>
<summary><b>Something can't be moved to the Bin</b></summary>

- **Another program is using it:** close the program and try again.
- **The system needs this place:** SpaceIT protects it on purpose.
- **The path is too long:** the Recycle Bin doesn't accept paths of 260 characters or more. Move the folder closer to
  the root of the disk first, or use **Delete permanently**.
</details>

<details>
<summary><b>Cleanup freed less than it showed</b></summary>

Files in use are skipped. Close the browser, Discord or the game and clean again.
</details>

<details>
<summary><b>The app doesn't open after downloading (macOS)</b></summary>

Go to **System Settings → Privacy & Security** and click **Open Anyway**. If that doesn't help:

```bash
xattr -dr com.apple.quarantine /Applications/SpaceIT.app
```
</details>

## Build from source

**Requirements:** Python 3.12.

```powershell
git clone https://github.com/SmileyyPK/SpaceIT.git
cd SpaceIT
py -3.12 -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
python -m spaceit           # run
python -m pytest            # tests
pip install pyinstaller pillow
python packaging\build.py   # dist\upload\SpaceIT-Windows.exe
```

On a Mac: `python3.12 -m venv .venv`, `source .venv/bin/activate` and the same commands with `/`.

The tests check:

- **scanning:** sizes, order, links, long paths, sparse files, cancelling, the same result with any number of threads;
- **the map:** the area of every tile matches its size, tiles don't overlap or stick out;
- **the Bin:** protected places, and a real move to the Bin (only on GitHub's machines);
- **deleting for good:** links, read-only files, files in use, long paths, protected places;
- **suggestions:** dates of folders, programs from the registry and Steam, what must never be suggested;
- **cleanup:** only inside its folders, links untouched, fresh and used files left alone;
- **the window:** scanning, map and tree selecting together, sorting, removing, nothing happens without a “yes”;
- **translations:** every key in both languages with the same placeholders;
- **updates and SmileyyHub options.**

The icon and the screenshots are made by scripts: `python scripts/make_icons.py` and
`python scripts/make_screenshots.py`.

## Architecture

```
spaceit/
├── app.py                  // start, single window, SmileyyHub options, update check
├── engine/                 // no interface here
│   ├── scanner.py          // disk → tree of nodes, totals per type, the largest files
│   ├── treemap.py          // squarified layout of the tiles
│   ├── categories.py       // extensions, file types and their colours
│   ├── cleanup.py          // caches and temporary files: counting and deleting
│   ├── suggest.py          // unused programs and folders
│   ├── trash.py            // the Bin, deleting for good and the protected places
│   └── drives.py           // disks and their free space
├── ui/
│   ├── window.py           // sidebar, pages, scanning and removing in the background
│   ├── map_page.py         // choosing a disk, progress, result
│   ├── treemap_view.py     // drawing the map
│   ├── tree_view.py        // the folder tree
│   ├── files_page.py       // Largest files
│   ├── clean_page.py       // Cleanup
│   ├── suggest_page.py     // Suggestions
│   ├── settings_page.py    // Settings
│   └── base.py, icons.py, actions.py, dialogs.py
├── theme.py, i18n.py, settings.py, paths.py, fmt.py
├── updates.py, selfupdate.py, hub.py   // shared by all Smileyy apps
└── assets/                 // icon and fonts
```

**Scanning.** Six threads take folders from a shared stack. `os.scandir` returns names, sizes and dates in one go, so
files are never opened. When all folders are read, sizes are added up from the deepest folder to the root.

**The map.** The squarified treemap algorithm (Bruls, Huizing, van Wijk) keeps the tiles close to squares. Files too small
to see share one area in their folder, so a million files are laid out in a moment. The tiles are painted once into an
image; moving the mouse only draws an outline.

**The tree** reads the scanned nodes directly and sorts a folder when it is first shown, so changing the order is
instant on any disk.

## Releasing a new version

The [`release.yml`](.github/workflows/release.yml) workflow in GitHub Actions runs the tests, builds the app for
Windows and both kinds of Macs and publishes it in Releases:

```bash
git tag v1.1.1
git push --tags
```

The app's version number comes from the tag. A manual run (**Actions → release → Run workflow**) only builds, without
publishing.

## Uninstall

1. Close SpaceIT and delete `SpaceIT-Windows.exe` or `SpaceIT.app`.
2. Delete the settings folder: `%APPDATA%\SpaceIT` or `~/Library/Application Support/SpaceIT`.

## License

[MIT](LICENSE): you may use, change and distribute this code as long as you keep the author notice.

The fonts [Space Grotesk](https://github.com/floriankarsten/space-grotesk) and
[JetBrains Mono](https://github.com/JetBrains/JetBrainsMono) are under the SIL Open Font License
(license files in `spaceit/assets/fonts`).

SpaceIT is inspired by [WinDirStat](https://windirstat.net) but contains none of its code.

---

<p align="center">Made by <a href="https://smileyypk.github.io">Smileyy</a> · more apps at <a href="https://smileyypk.github.io">smileyypk.github.io</a></p>
