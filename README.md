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

The command PIN is never saved in Home Assistant. Enter it when a command asks for it. Do not store it as a lock default code, and do not paste Tesla tokens, TalkToTesla keys, or the PIN into chat or logs.

## Entities

Each vehicle is a device. The manufacturer is shown as **Tesla (via TalkToTesla)**. The integration adds:

- Doors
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
- Boombox

Home Assistant always sends boot and frunk commands to TalkToTesla. The backend wakes the car, reads fresh boot and frunk state, and moves the lid only when that reading matches the request. Home Assistant treats `result: sent` as success. `already_open`, `already_closed`, `unsupported`, and `state_unknown` are shown as errors. A response with no `result` is treated as failed, because an older backend may have toggled the lid. Boot close posts `/trunk/close`, never bare `/trunk`. The frunk stays open-only. The last known state can grey out Close in the UI, but that display state is not used to decide the command.

## Command PIN

TalkToTesla decides which commands need a PIN. The backend accepts exactly four digits. Home Assistant reads `GET /fleet/pin` when it starts, every 60 seconds, and again before every command. That GET does not wake the car. A command whose PIN setting is off is sent with no prompt and no PIN. If a command needs a PIN and the account has none, Home Assistant says to set a PIN on the TalkToTesla account. When a service stops requiring a PIN, its keypad stays in the entity registry and is marked unavailable, so its name and area are kept. If TalkToTesla does not return the PIN map, Doors does not ask for a code, so lock and unlock still work without inventing a PIN. The keypads stay available in that state so a PIN can be entered in the UI. Home Assistant still sends a PIN you supply. If unlock then fails because a PIN is required, Home Assistant asks you to enter it on the Unlock doors PIN keypad.

For a normal install, leave the API address alone. Testing against the dev1 fake cars uses `TALKTOTESLA_API_BASE=https://dev1.api.t-2-t.link` and, only on dev1, `TALKTOTESLA_OAUTH_MOCK=1` so account linking uses the fake account.

Home Assistant can show a keypad only on lock entities. The **Doors** entity locks and unlocks the car, and its state reads Locked or Unlocked. It asks for a code only when both locking and unlocking need the PIN. When only one of those needs the PIN, that direction gets its own keypad, **Unlock doors PIN** or **Lock doors PIN**, so the other direction is not asked. Boot, frunk, climate, charge, and boombox work the same way: while the backend requires a PIN, the matching keypad asks for the code. **Boot PIN** opens the boot with Unlock and closes it with Lock. **Frunk PIN** can only open the frunk.

While a lid needs a PIN, the Boot or Frunk cover still shows open or closed, and its Open and Close buttons are hidden so a cover command cannot skip the keypad. Climate and charge controls that need a PIN point you at the PIN entity.

Administrators and automations can call `talktotesla.command` with `vin`, a supported `action`, and `pin` for that call only:

```yaml
action: talktotesla.command
data:
  vin: "5YJ3E7EAXPF000001"
  action: unlock
  pin: "1234"
```

Home Assistant never stores the PIN. A PIN-required command sends the PIN on that same request. A service the integration does not already show still gets a keypad when the backend marks it PIN-required. If the backend later rejects a command with `pin_required`, Home Assistant refreshes the map and shows that error. The errors are:

- `pin_not_set`: set a PIN in TalkToTesla first
- `pin_required`: the PIN was missing
- `pin_incorrect`: the PIN was wrong and nothing was sent to the car
- `pin_locked`: five wrong PINs lock PIN checks for 15 minutes

A command whose PIN setting is off, such as lock by default, needs no PIN.

## Documentation

Full setup, PIN, and plan notes: [https://t-2-t.link/home-assistant](https://t-2-t.link/home-assistant)

## License

This project is licensed under the [MIT License](LICENSE).
