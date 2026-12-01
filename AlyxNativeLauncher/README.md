# Alyx Native for MoltenVR

A small macOS setup and play app for the native ARM64 version of Half-Life: Alyx. Built on [VeRantyx](https://github.com/Ag3497120/VeRantyx), with the MoltenVR bridge and native Alyx fixes.

## Requirements

- A Mac with Apple Silicon and macOS 14.2 or later.
- Steam for macOS, signed in to an account that owns Half-Life: Alyx.
- [MoltenVR](https://moltenvr.com/) installed and set up with your headset.
- Space for Alyx and its native runtime. A new installation downloads the game from Steam.

CrossOver, NotProton, Xcode and a separately installed Python are not required.

## Download

Download **Alyx-Native-1.0.1.zip** from the [launcher release](https://github.com/armax9/VeRantyx/releases/tag/alyx-native-launcher-v1.0.1). Extract the archive and open the app.

## Setup

1. Copy **Alyx Native.app** to Applications and open it.
2. Follow the sidebar. Open Steam and sign in.
3. In **Game Files**, select an existing Alyx folder or choose **New Installation**. Click **Download Game Files** to obtain any missing game and Linux ARM64 files through your Steam account.
4. Click **Install Runtime**.
5. Open MoltenVR, then click **Prepare and Play**. Shader preparation shows progress; you can put on the headset when it finishes.
6. Use **Play** for subsequent launches. Choose Auto fidelity or a fixed level, select the game language, and add launch options if desired. Use **Stop** to close the game and save its shader cache.

The runtime stays in your chosen Alyx folder. The app remembers your selections. Render resolution follows MoltenVR at startup. Existing saves and settings are preserved. Shader caches are made on your own Mac; newly encountered materials can still compile during play.

Steam handles authentication and ownership. The app does not collect Steam passwords or redistribute Alyx files. Downloads require access to Steam and Debian mirrors. The bundled build pins tested game manifests; access depends on your Steam account.

## Shared saves and Steam Cloud

Native and Windows Alyx share the ordinary `game/hlvr/save` folder. Existing native saves are migrated automatically, including Windows slot names; separate conflicting folders are preserved under `verantyx-save-backups`. The launcher also connects macOS Steam’s Cloud save location to the same files, including installations on external drives. Keep Steam Cloud enabled, exit the game normally, and let Steam finish syncing before continuing on another computer.

Updating from 1.0.0 only requires opening the new app and pressing **Play**. The save helper updates automatically; reinstalling the engine or rebuilding the shader cache is unnecessary.

## Build and provenance

Run `bash build.sh` on an Apple Silicon Mac with Apple's command line tools. The output is `dist/Alyx Native.app`. The build signs the bundled native code locally. This distribution is not Apple-notarized; macOS may require **Open Anyway** in Privacy & Security after a download.

Runtime baseline: VeRantyx commit `fb261bc80693ee10912398cb42758c2351c2c1a1`, including the upstreamed native input, fog/shadow, cache, menu and MoltenVR integration work. The setup adds standalone Python, automatic Debian library installation, native Steam depot downloads and a graphical launcher. Third-party notices and licenses are included in the app resources. VeRantyx runtime source is available from the linked project at the pinned revision; launcher sources are included alongside this README.

Local validation covers installation over an existing Alyx copy, repeat installation, shader preparation and managed shutdown. A fresh account download and play on other Macs still need testing. Hardware performance varies.
