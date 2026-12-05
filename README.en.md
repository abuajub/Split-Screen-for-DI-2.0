# Split-Screen for Disney Infinity 2.0

[Русский](README.md)

A patch for **Disney Infinity 2.0 Gold Edition on Windows** that lets two players share a screen in local co-op. This repository contains the build scripts. You'll need the files from your own copy of the game to build the patch.

## Playing local co-op

1. Launch the game and load a world. Start with Toy Box.
2. Hold **Start / Menu** on Player 2's controller for about one second.
3. If the game prompts you to place a figure, choose the guest's character in the Virtual Base.

Player 1 can use a keyboard and mouse or a separate controller. When several controllers are connected, player 2 joins using a free XInput controller. The patch also updates cameras, input in menus and the Toy Box editor, and figure and Power Disc selection for the guest.

With one controller, hold **Start / Menu** for about one second. Player 1 automatically switches to keyboard and mouse, and player 2 takes over the controller.

Choose the game language in **Settings** on the main menu. After you confirm, the game closes and uses the selected language the next time it starts.

In the same menu, set **Player Name 1** and **Player Name 2** independently. Names appear in player lists, take effect immediately, and are saved for future launches.

## Known issues

- When both players share the same view, they cannot accept each other’s invitations.
- When Player 2 is connected, opening the Feats menu kicks you out of the game.

## Installation and recovery

If you have the prebuilt `Split Screen for DI 2.0 v63` folder, close the game, run `Install.cmd`, and select the folder containing `DisneyInfinity2.exe`. The installer saves and verifies copies of all three files in `Split-Screen Backups` inside the game folder before replacing them. If a replacement fails, it attempts to restore any files it already replaced.

For a manual installation, first copy the following files from the game folder to a backup folder, preserving their directory structure. Then copy the corresponding files from your build into the game folder at the same relative paths.

- `DisneyInfinity2.exe`
- `assets/controls/controls.zip`
- `assets/presentation/presentation.zip`

To restore the game to its previous state, close it and copy these files from the appropriate backup back into the game folder, replacing the installed copies.

## Building from source

You'll need Python 3.10 or later, the `pefile` and `keystone-engine` packages, and the original files from a compatible game build. The scripts check SHA-256 hashes for the executable and for archives with known original versions. Build from clean game files or backups of those files.

The archive scripts use helper modules from [Restored Multiplayer for Disney Infinity 1.0 Gold Edition](https://github.com/accountrev/infinity-restored-mp). Place the `infinity-restored-mp-main` folder in your Windows profile's `Downloads` directory. If you keep it somewhere else, update `REFERENCE` in [build_collection_assets.py](build_collection_assets.py).

Run the following commands in PowerShell from the root of this repository. If `infinity-restored-mp-main` is already in `Downloads`, skip `git clone`.

```powershell
py -m pip install pefile keystone-engine
git clone https://github.com/accountrev/infinity-restored-mp.git "$env:USERPROFILE\Downloads\infinity-restored-mp-main"
```

Set `$stock` to the folder containing your clean game files and `$out` to a new output folder. Each script stops if its output file already exists.

```powershell
$stock = 'C:\Games\Disney Infinity 2.0 Gold Edition'
$out = 'build\split-screen'

py .\build_toybox_test.py "$stock\DisneyInfinity2.exe" "$out\DisneyInfinity2.exe" --arenas-and-discs --language-settings --player-name-settings

py .\build_collection_assets.py `
  "$stock\assets\presentation\presentation.zip" "$out\intermediate\presentation.zip" `
  --guest-discs --language-settings --player-name-settings `
  --reader-controls "$stock\assets\controls\controls.zip" "$out\intermediate\controls.zip"

py .\build_collection_assets.py `
  "$out\intermediate\presentation.zip" "$out\assets\presentation\presentation.zip" `
  --shared-editor-ui `
  --editor-controls "$out\intermediate\controls.zip" "$out\assets\controls\controls.zip"
```

For installation, use the three files in the root of `$out` and its `assets` folder. The `intermediate` folder contains files used during the build.

## Additional scripts

- [build_collection_assets.py](build_collection_assets.py) can also build archives for the Virtual Base interface and in-game warnings. Run `py .\build_collection_assets.py --help` to see the available options.
- [restore_playset_pvp.py](restore_playset_pvp.py) restores PvP challenge records in the Avengers and Guardians of the Galaxy archives.
- [restore_waterfront.py](restore_waterfront.py) restores the Waterfront and Statue of Liberty PvP challenges in the Spider-Man Play Set.
