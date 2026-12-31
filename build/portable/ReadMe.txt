AmigaVision Portable - ECS and AGA
==================================

Portable runs AmigaVision from your own Workbench. It's intended for
users who already manage their own drives and assigns.

New to AmigaOS? Start with a pre-built, bootable AmigaVision image
from https://amiga.vision.

Before you start
----------------
* Use AmigaOS 3.0 or later with C:IconX, lowlevel.library and
  diskfont.library. Both editions require active NTSC monitor modes.
* Keep AVSPrefs:, AVS:, AGS: and WHD0: free. Run Assign in a Shell to check.
* Check that your storage driver can reach the whole content volume
  and that its filesystem supports long filenames.
* Back up saves and favourites before replacing any content. Include
  game drawers if you keep saves there.

Choose one way to run Portable
------------------------------
HDF   The Portable disk includes the catalogue. If you have an .xz
      file, decompress it first. Mount the HDF as a writable second
      hard disk with its own RDB. Boot from your usual system disk.

LHA   Use a fresh copy of the AmigaVision content from the same
      edition and build as the overlay. Extract the archive with
      native LhA 2.15 in the drawer containing AVS, AVS-MedRes and WHD.
      Preserve script bits and comments. See Getting started in the
      guide for the command and the six scripts to check.

Both formats include the Kickstart ROMs and matching .RTB files for
WHDLoad. If you already use WHDCOMMON:, Portable keeps your mapping.

Launch and quit
---------------
1. HDF   Double-click AmigaVision Portable on the Workbench desktop.
   LHA   Open the drawer where you extracted the overlay and
         double-click AmigaVision Portable.

2. Portable sets up temporary assigns and search paths, finds your
   save drawer and loads your preferences. If the save reminder
   appears, press Return to continue to the full-screen menu.

3. Choose Exit to Workbench when finished. Portable removes the
   assigns and paths it added. Your existing mappings, saves and
   favourites stay in place. Wait for the launcher to close before
   unmounting the disk.

Where your data goes
--------------------
Favourites use your existing WHDSaves: mapping. Otherwise Portable
uses Saves:WHDSaves if Saves: exists, or WHDSaves beside Runtime.
Use writable storage with soft links and filenames of at least 37 bytes.

WHDLoad games may save elsewhere. If you have S:WHDLoad.prefs, check
its SavePath setting. Individual titles can override it.

Back up AVS-Prefs beside Runtime to keep personal menu choices. Music
starts muted on a 68000. Display timing and scaling stay on the host.

Help and recovery
-----------------
Open AV-Portable.guide in MultiView for setup and troubleshooting.

For diagnostics, run AV-Portable (Debug). Note any console errors.
Once back in Workbench, copy RAM:AmigaVision-Portable.log before
rebooting. After an interrupted session or incomplete cleanup, reboot
before starting Portable again.
