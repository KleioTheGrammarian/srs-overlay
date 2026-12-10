# Showcase video: full installation

Reference for recording the install from download to first text. Times are from test
runs on this PC; they depend mostly on the internet connection.

## Reset to a brand-new PC's state (before every take)

1. **Quit Scriptorium from the tray**: the installed copy *and* your own copy from the sources.
   Only one copy runs at a time, so if yours is running, the installed one just opens
   *your* window, with your real cards and texts.
2. **Uninstall**: Settings → Apps → Installed apps → Scriptorium → Uninstall. This removes
   the program, its Start-menu entry and OdyCy (shared with your sources copy, which loses
   it too until it's reinstalled).
3. **Delete `%APPDATA%\Scriptorium`** (paste it into File Explorer's address bar).
   Uninstalling keeps it on purpose, and without deleting it the welcome window won't appear.
4. Check `%LOCALAPPDATA%\Scriptorium` is gone. If OdyCy is still there, the welcome window
   shows its tick greyed out and doesn't install it.

Or record in **Windows Sandbox**, which is clean every time and needs no reset.

## Before pressing record

- **Download the installer from the share link**, as testers will. A copy built on this PC
  has no "downloaded from the internet" mark, so Windows' "protected your PC" screen
  won't appear for it.
- **Your username shows** in the install folder path on the installer's third screen
  (`C:\Users\<you>\AppData\Local\Programs\Scriptorium`): blur it or cut it.
- **Tray icon**: Windows 11 hides new ones under the ^ arrow. To show it on screen, turn
  Scriptorium on in Settings → Personalization → Taskbar → Other system tray icons
  (after the first start).
- **Do not disturb** hides Scriptorium's "set up" notification too. That only matters
  if you close the setup window to show it carrying on in the background.
- About 550 MB will download, so use a steady connection.

## Shot list

| # | Screen | What to do / say | Time |
|---|---|---|---|
| 1 | Browser download | It may warn the file isn't commonly downloaded: **Keep**. | — |
| 2 | "Windows protected your PC" | **More info → Run anyway**. It appears because the installer isn't code-signed yet. | — |
| 3 | Information | Scriptorium is free software under the GNU GPL, with no warranty: nothing to accept. **Next**. | — |
| 4 | Select Destination Location | Installs for you alone, no admin prompt. **Next**. | — |
| 5 | Select Additional Tasks | "Put a shortcut on the desktop" (off to begin with). **Next**. | — |
| 6 | Ready to Install | **Install**. | ~10 s |
| 7 | Finished | "Start Scriptorium" ticked → **Finish**. Python is built in: nothing else to install. | — |
| 8 | **Welcome to Scriptorium** | Dictionaries are downloaded and built once, then everything works offline. Ticked to begin with: **Ancient Greek** (LSJ and Middle Liddell), **With OdyCy, the accurate lemmatizer** (reads each word in its sentence), **Latin** (Lewis & Short, Lewis's Elementary, Whitaker's Words), **Also import ten well-known texts in each**. Click **Set up**. | — |
| 9 | **Setting up** | Steps tick off one by one, with a progress bar and timer. You can close the window: it carries on in the background and the tray icon says when it's done. | ~10–11 min |
| 10 | **All set** | **Open the Library**: the twenty starter texts are there. | — |
| 11 | Library → open a text | Click a word to see its dictionary entry. Optional: Settings shows OdyCy installed. | — |
| 12 | Cards | **Greek Top 1000** and **Latin Top 1000** are already in the deck list, turned off: tick **1–100** to start on the hundred commonest words. | — |

### Step 9: order and rough times (cut or speed up the long one)

1. Greek dictionaries: **~6 min**, the bulk of the wait
2. OdyCy, the accurate Greek lemmatizer: ~1½–2 min
3. Ten Greek starter texts: ~1 min
4. Latin dictionaries: ~1 min
5. Ten Latin starter texts: ~½ min

## If something goes wrong on camera

- **"Setup didn't finish"** (usually the connection): **Try again** picks up where it
  stopped; finished steps stay finished.
- **Setup stopped** (Stop pressed): **Carry on**.
- Errors are logged to `%APPDATA%\Scriptorium\error.log` (Settings → *Open data folder*).
- If the installer says Scriptorium is running, quit it from the tray first (step 1 above).
