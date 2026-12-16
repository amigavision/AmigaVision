#!/bin/bash
# Logo from https://amiga.vision/images/amigavision.svg
set -euo pipefail
cd "$(dirname "$0")"
blue='#4182e4'
font=./setup.ttf
# 412 x 42 SVG at an exact 3x scale.
magick -background "$blue" -density 288 amigavision.svg -resize 1236x126 \
    -gravity center -extent 1920x1080 -depth 8 PNG24:splash.png
message() {
    magick splash.png -roll +0-160 -gravity center -font "$font" -pointsize 36 \
        -fill white -annotate +0+120 "$2" "PNG24:$1.png"
}
message install 'Installing MiSTer and AmigaVision

Please leave the power on until MiSTer restarts'
message resize 'Expanding MiSTer storage to fill the SD card

Please leave the power on until MiSTer restarts'
message finish 'Installing the MiSTer bootloader

MiSTer will restart into AmigaVision'
prompt='AmigaVision display setup

1    1080p / 4K TV (default)      2    1200p      3    1280p      4    1440p      5    1600p

Type a number and press Enter'
message display "$prompt

1080p will be selected after 30 seconds"
message manual "$prompt"
message error 'Installation failed

Power off and reflash the SD card'

# Match the native renderer's step-specific fallback messages.
steps=('Starting setup' 'Mounting AmigaVision' 'Checking AmigaVision files'
    'Unpacking MiSTer' 'Copying and verifying Linux' 'Setting the HDMI mode'
    'Checking the SD card layout' 'Unmounting AmigaVision' 'Checking exFAT before expansion'
    'Expanding exFAT' 'Updating the partition table' 'Installing the bootloader'
    'Copying the menu and scripts' 'Setting the network address')
mkdir -p errors
for i in "${!steps[@]}"; do
    printf -v step '%02d' "$((i+1))"
    case "$step" in
        01|10|11|12) detail='Power off and report this step number' ;;
        *) detail='Power off and check MRFUSION for AV-ERROR.TXT' ;;
    esac
    message "errors/av-$step" "Setup stopped at step $step - ${steps[i]}

$detail"
done

# Credit only the initial splash, after deriving the other screens.
magick splash.png -gravity center -font "$font" -density 72 -pointsize 36 \
    -fill white -annotate +0+140 'MiSTer Fusion Installer by Michael Smith' PNG24:splash.png
