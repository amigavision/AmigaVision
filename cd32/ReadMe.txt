# AmigaVision CD32 Setup for MiSTer 

A ready-to-go package for playing Amiga CD32 games on MiSTer’s Amiga core.

If you are unfamiliar with the Amiga CD³², it was essentially an Amiga 1200 with a 2× speed CD drive, packaged with gamepads and in a console form factor. It was released in September 1993. 

While the CD³² never really got its time to shine because of Commodore's bankruptcy soon after launch, there are some fun expansions of existing Amiga games with great CD audio and Full Motion Video intros, so some of its ~150 games are worth checking out.

## 📥 Installation

This standalone package uses the Amiga (Minimig) core’s native CD32 support. The same launchers work with games on SD, USB and NAS. You supply the disc images.

1. Make sure MiSTer Main and the Amiga core are on the latest versions with native CD32 MGL support.
2. Copy the package contents to the root of your MiSTer installation. Merge the folders to keep your other cores and settings.
3. Check that “Start CD32 Game” is available in the Amiga core menu. If it’s unavailable, make sure the first `Amiga` folder MiSTer finds contains the included `CD32.rom` file. See the search order below.
4. Put your CHDs in a `games/AmigaCD32` folder. Match the filenames at the end of this file, including spaces and years.

### Where to put your games

MiSTer uses the first AmigaCD32 folder it finds. On a standard SD installation it checks these locations in order:

* USB drives 0 through 5 — `/media/usb0/games/AmigaCD32/` through `/media/usb5/games/AmigaCD32/`
* Network — `/media/network/games/AmigaCD32/`
* CIFS — `/media/fat/cifs/games/AmigaCD32/`
* SD card — `/media/fat/games/AmigaCD32/`

At each location MiSTer also checks for a legacy `AmigaCD32` folder at the storage root first. Even an empty folder can hide games on another drive. Keep the collection together and mount network shares before launching a game. The ROM lookup uses the same search order for the separate `Amiga` folder.

### MiSTer.ini settings

For AmigaVision’s 1080p and 4K display presets and 5× PAL Overscale, set the following in the global [MiSTer] section of MiSTer.ini:

```
video_mode_pal=9
```

This selects 1080p at 50 Hz for PAL. It also affects other PAL cores unless you override their video mode individually, but very few consoles run in PAL — if you want the. Each launcher loads its own gamma, scaler, shadow mask and vertical adjustment settings.

If you run other console or computer cores in PAL mode, just add local overrides to those specific cores. This needs to be the global default since it needs to apply to all the various CD32 MGLs.

## ⬆️ Upgrading

Replace the previous launchers in `_Console/_Amiga CD32 Games` and install the new visual settings. Native launchers use the `CD32_` prefix to avoid loading old `CD32-` configs. 

Keep a backup of `CD32-Saves.hdf`. The native core uses NVRAM and does not import saves from that HDF. The old CD32Emulator hard disk images and storage-specific packages are no longer required.

## 🛝 Playing a Game

* Navigate to `Console` → `Amiga CD32 Games`
* Select the game you want to play.
* Enjoy your game!

## 🗺️ Mapping Controller Inputs

Some Amiga CD32 games are up-to-jump or up-to-accelerate, which is OK if you have a joystick, but might be awkward if you use a gamepad. Consult MiSTer's documentation to remap buttons for these games.

## 🕹️ Game Recommendations

The CD32 wasn't exactly a paragon of a console with incredible games, and was cut short by Commodore's unfortunate bankruptcy before it could really prove itself. However, if you are looking for a starting point, here are some games to check out:

* **Fightin' Spirit** — Probably the best Street Fighter 2 clone on the Amiga.
* **Chaos Engine** — True Amiga classic, two-player mode is especially fun.
* **Beneath a Steel Sky** — Great point & click adventure in the Lucasfilm style with voice acting — does require a mouse, though.
* **Super Stardust** — Enter `BZZZZZZZZZB` to jump straight to its iconic tunnel sequence.
* **Worms** — This legendary game series got its start on the Amiga.
* **Pinball Fantasies** — Move over, every 16-bit pinball game created! This is the one that set the standard.
* **Fury of the Furries** — Great platform game. This game is up-to-jump, which works great with joysticks, but remap in MiSTer if you have a gamepad.
* **Banshee** — Fun shoot'em-up, and the pixel art is next-level.
* **Flink** — Did someone say pixel art? Gorgeous platformer.
* **Bubba 'N' Stix** — Unique platformer with a cartoon intro and great CD soundtrack.
* **Disposable Hero** — Surprisingly good shoot'em-up.
* **Naughty Ones** — Late-stage platformer made by one of the most influential Amiga demo groups.
* **Speedball 2** — Does not have the iconic music of the original Amiga version, but new voice-over and great ambient soundscapes makes this a great 2-player experience.
* **Super Skidmarks** — Great overhead racer. If you loved RC Pro-AM on Nintendo, you will love this. Supports 4 players at once, because you can easily get 3 of your closest friends together for a retro game night, right? Right?
* **Superfrog** — Every system needs a mascot platformer, obviously. This game is arguably the one for Amiga. Ignore Zool, play this instead.

## 🐭 Games That Still Require a Mouse

There are a few games that still require mouse because the game demands it. These are:

* Beneath a Steel Sky 
* Magic Island
* Theme Park

## ↕️ 68 Games Will Use 5×PAL Overscale

As you may know, AmigaVision has per-game [5×PAL Overscale presets] for games that support it, which optimizes scaling for 1080p/4K. With this setup, we are bringing that same support to CD32!

The following 68 games will use hand-tuned 5×PAL Overscale presets:

* Arabian Nights
* Beavers
* Beneath a Steel Sky
* Black Viper
* Brian the Lion
* Brutal Paws of Fury
* Brutal Football
* Bubba N Stix
* Castles II - Siege & Conquest
* Chambers of Shaolin
* Chaos Engine
* D/Generation
* Darkseed
* Death Mask
* Dennis
* Diggers
* Disposable Hero
* Emerald Mines
* Exile
* Fields of Glory
* Fire Force
* Flink
* Fly Harder
* Frontier - Elite II
* Fury of the Furries
* Global Effect
* Guardian
* Gulp
* Gunship 2000
* Heimdall 2
* Humans
* Impossible Mission 2025
* International Karate
* James Pond 2 - Robocod
* John Barnes European Football
* Jungle Strike
* Kid Chaos
* Labyrinth of Time
* Lamborghini American Challenge
* Legends
* Marvin's Marvellous Adventure
* Nigel Mansell's World Championship
* PGA European Tour
* Pirates Gold
* Projekt Lila
* Road Avenger
* Roadkill
* Ryder Cup by Johnnie Walker
* Seven Gates of Jambala
* Soccer Kid
* Speedball 2
* Strip Pot
* Subwar 2050
* Summer Olympix
* Super Street Fighter II Turbo
* Surf Ninjas
* Syndicate
* Theme Park
* Time Gal
* Top Gear 2
* Total Carnage
* Trolls
* UFO - Enemy Unknown
* Vital Light
* Whale's Voyage
* Wild Cup Soccer
* Wing Commander

## 📝 Addendum: File Naming Convention

Here are the file names that the setup expects for it to work properly — without these filenames, the game will not launch:

```
Alfred Chicken (1993).chd
Alien Breed - Tower Assault (1994).chd
Alien Breed 3D (1995).chd
Alien Breed Special Edition (1994).chd
Arabian Nights (1993).chd
Arcade Pool (1994).chd
Banshee (1994).chd
Base Jumpers (1995).chd
Beavers (1994).chd
Beneath a Steel Sky (1994).chd
Benefactor (1994).chd
Black Viper (1996).chd
Brian the Lion (1994).chd
Brutal - Paws of Fury (1995).chd
Brutal Football (1994).chd
Bubba 'N' Stix (1994).chd
Bubble and Squeak (1994).chd
Bump 'N' Burn (1994).chd
Castles II - Siege & Conquest (1993).chd
Castlevania (2025).chd
Chambers of Shaolin (1993).chd
Chaos Engine (1994).chd
Clockwiser (1994).chd
Clou! (German) (1994).chd
Clue! (1994).chd
D-Generation (1993).chd
Dangerous Streets (1993).chd
Darkseed (1994).chd
Death Mask (1994).chd
Dennis (1993).chd
Diggers (1993).chd
Disposable Hero (1994).chd
Dizzy Collection (1994).chd
Donk! The Samurai Duck! (1993).chd
Emerald Mines (1994).chd
Exile (1995).chd
F17 Challenge (1993).chd
Fears (1995).chd
Fields of Glory (1994).chd
Fightin' Spirit (1996).chd
Final Gate (1997).chd
Fire Force (1993).chd
Flink (1994).chd
Fly Harder (1993).chd
Frontier - Elite II (1994).chd
Fury of the Furries (1994).chd
Global Effect (1994).chd
Gloom (1995).chd
Grandslam Gamer Gold Collection (1995).chd
Guardian (1995).chd
Gulp! (1994).chd
Gunship 2000 (1994).chd
Heimdall 2 (1994).chd
Humans (1994).chd
Humans 3 (1997).chd
Impossible Mission 2025 (1994).chd
International Karate + (1994).chd
James Pond 2 - Robocod (1993).chd
Jetstrike (1995).chd
John Barnes European Football (1993).chd
Jungle Strike (1994).chd
Kang Fu (1996).chd
Kid Chaos (1994).chd
Kingpin - Arcade Sports Bowling (1995).chd
Labyrinth of Time (1994).chd
Lamborghini - American Challenge (1994).chd
Legends (1996).chd
Liberation - Captive II (1994).chd
Litil Divil (1994).chd
Lunar-C (1993).chd
Magic Island (Czech) (1995).chd
Manchester United - Premier League Champions (1994).chd
Marvin's Marvellous Adventure (1995).chd
Mean Arenas (1993).chd
Microcosm (1994).chd
Morph (1993).chd
Naughty Ones (1994).chd
Nick Faldos Championship Golf (1994).chd
Nigel Mansell's World Championship (1993).chd
Oscar (1993).chd
Overkill (1993).chd
PGA European Tour (1994).chd
Pinball Fantasies (1993).chd
Pinball Illusions (1995).chd
Pinball Prelude (1996).chd
Pirates! Gold (1993).chd
Pong4K (2019).chd
Prey - An Alien Encounter (1993).chd
Project-X (1993).chd
Projekt Lila (German) (2016).chd
Quik the Thunder Rabbit (1994).chd
Rise of the Robots (1994).chd
Road Avenger (2018).chd
Roadkill (1995).chd
Ryder Cup by Johnnie Walker (1993).chd
Sabre Team (1994).chd
Seek & Destroy (1993).chd
Seven Gates of Jambala (1993).chd
Shadow Fighter (1995).chd
Soccer Kid (1994).chd
Soccer Superstars (1995).chd
Speedball 2 (1995).chd
Speris Legacy (1995).chd
Striker (1994).chd
Strip Pot (1994).chd
Subwar 2050 (1994).chd
Summer Olympix (1994).chd
Super Methane Bros (1994).chd
Super Skidmarks (1995).chd
Super Stardust (1994).chd
Super Street Fighter II Turbo (1995).chd
Superfrog (1994).chd
Surf Ninjas (1993).chd
Syndicate (1995).chd
Theme Park (1995).chd
TimeGal (2017).chd
Top Gear 2 (1994).chd
Total Carnage (1994).chd
Trivial Pursuit (1994).chd
Trolls (1993).chd
UFO - Enemy Unknown (1994).chd
Ultimate Body Blows (1994).chd
Vital Light (1994).chd
Whale's Voyage (1994).chd
Wild Cup Soccer (1994).chd
Wing Commander (CD32 Enhanced) (1993).chd
Worms (1995).chd
Zool (1993).chd
Zool 2 (1994).chd
```

[https://amiga.vision/5x]:https://amiga.vision/5x
[https://amiga.vision/cd32]:https://amiga.vision/cd32
[5×PAL Overscale presets]:https://amiga.vision/5x
