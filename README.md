# TalkToTesla for Home Assistant

Custom Home Assistant integration for [TalkToTesla](https://t-2-t.link). Home Assistant links to your TalkToTesla account, then controls the car through the TalkToTesla API. Tesla tokens stay on TalkToTesla.

Setup guide: [https://t-2-t.link/home-assistant](https://t-2-t.link/home-assistant)

This repository contains only the Home Assistant custom integration. It is not the TalkToTesla server.

## What you need

1. A TalkToTesla account signed in with Tesla.
2. The TalkToTesla virtual key paired in the Tesla app and approved on the car: [https://tesla.com/_ak/t-2-t.link](https://tesla.com/_ak/t-2-t.link).
3. [HACS](https://hacs.xyz/) installed, or a manual copy of this integration.
4. Premium for commands that change the car. Listing vehicles, reading status, and waking the car stay free.

## Install with HACS

1. Open HACS in Home Assistant.
2. Search for **TalkToTesla** and download it.
3. Restart Home Assistant.

If TalkToTesla is not in the default HACS list yet, add this repository as a custom repository:

1. Open HACS.
2. Open the menu and choose **Custom repositories**.
3. Add `https://github.com/wkdmarty/talktotesla-home-assistant` with category **Integration**.
4. Search for **TalkToTesla** and download it.
5. Restart Home Assistant.

HACS My link:

[Add TalkToTesla in HACS](https://my.home-assistant.io/redirect/hacs_repository/?owner=wkdmarty&repository=talktotesla-home-assistant&category=integration)

## Manual install

1. Copy the `custom_components/talktotesla` folder from this repository into your Home Assistant config directory, so you have `config/custom_components/talktotesla/manifest.json`.
2. Restart Home Assistant.

## Link your account

1. Go to **Settings → Devices & services → Add integration** and choose **TalkToTesla**.
2. Sign in on the TalkToTesla site and approve the link. Home Assistant uses the public client `talktotesla-ha`. You do not enter a client secret.
3. Optionally open the integration options and save the command PIN used for gated services.

Do not paste Tesla tokens, TalkToTesla keys, or the command PIN into chat or logs.

## Entities

Each vehicle is a device. The integration adds:

- Lock
- Climate
- Boot (open and close)
- Frunk (open only)
- Battery
- Range
- Charging
- Online
- Wake
- Charge start
- Charge stop

Home Assistant always sends boot and frunk commands to TalkToTesla. The backend wakes the car, reads fresh boot and frunk state, and moves the lid only when that reading matches the request. Home Assistant treats `result: sent` as success. `already_open`, `already_closed`, `unsupported`, and `state_unknown` are shown as errors. A response with no `result` is treated as failed, because an older backend may have toggled the lid. Boot close posts `/trunk/close`, never bare `/trunk`. The frunk stays open-only. The last known state can grey out Close in the UI, but that display state is not used to decide the command.

## Documentation

Full setup, PIN, and plan notes: [https://t-2-t.link/home-assistant](https://t-2-t.link/home-assistant)

## License

This project is licensed under the [MIT License](LICENSE).
