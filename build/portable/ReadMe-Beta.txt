AmigaVision Portable - LHA beta
===============================

Requirements
------------
* AmigaOS 3.0 or later with active NTSC modes and native LhA 2.15.
* AVS:, AGS: and WHD0: must be free.
* Before attaching a full release image, check that Data: is free
  on your Amiga, both as a volume name and as an assign.
* Use a writable copy of the release and a Portable LHA archive from
  the same edition and build. Back up your saves and favourites.

Preparing your AmigaVision media
--------------------------------
Use a release image such as AmigaVision-Amiga-2026.12.12-r3.img.
Writing the image erases the target drive or card. The image is
bootable, so select your usual Workbench disk at startup.

Emulator      Attach the image as a second hard disk.

Internal IDE  Write the image to a spare drive. With the Amiga
              switched off, connect it as a second drive.

PCMCIA        Write the image to a spare card. Start Workbench, then
              insert the card. You need RDB automount enabled and
              PFS support. We tested CFD 3.0 from Aminet.

Installing Portable
-------------------
1. Check that the AmigaVision Data: volume appears. Stop if you see
   two Data icons or are unsure which disk Data: opens. Portable may
   give no warning. Cancel any format request.

2. The image may add AmigaVision, DOpus, DeliTracker, Shell and Apps
   to your desktop. Shift-click only the icons the image added and
   choose Icons > Put Away in Workbench. Leave disk icons alone.

3. Extract the Portable LHA archive onto the AmigaVision Data: volume
   alongside AVS, AVS-MedRes and WHD. For example, if you saved the
   archive as RAM:overlay.lha, run this in a Shell.

       LhA -a -m x RAM:overlay.lha Data:

4. After successful extraction, open Data: and double-click
   AmigaVision Portable. If asked to use another installation,
   press Return to cancel and report both paths.

Multiple, deferred, PATH and changing assigns are unsupported.

Testing
-------
Switch resolution, try a WHDLoad title, exit to Workbench and relaunch.
Quit again and wait for Portable to close. If using PCMCIA, unmount
the card safely before removal.

Please report your AmigaOS version, storage setup, AmigaVision
release and any error messages.
