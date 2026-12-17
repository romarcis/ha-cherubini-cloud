# Cherubini Cloud for Home Assistant

<img src="custom_components/cherubini_cloud/brand/icon.png" alt="" width="96" align="right">

Control **Cherubini Wi-Fi motors** (awnings and roller shutters) from Home Assistant through the same cloud used by the **BT Remote** (BrianzaTende) and **Cherubini Meta** apps.

Each motor becomes a `cover` entity with open, close, stop and set position. It works with voice assistants, automations and any dashboard card.

> **Unofficial integration.** It is not made, endorsed or supported by Cherubini S.p.A. or BrianzaTende. The cloud API is undocumented: it was worked out from the official app and may stop working if the manufacturer changes it. Use at your own risk.

## Tested hardware

| Motor | App | Type | Status |
|---|---|---|---|
| BT RED WI-FI 40/17 (Cherubini Ora Wi-Fi) | BT Remote | Awning | ✅ Working |

Other Cherubini Wi-Fi motors that show up in the BT Remote / Meta app (Ora, Open, Senso, Insta, Dimio Wi-Fi) use the same commands and will probably work. Please open an issue to report other models, working or not.

## Before you start: one session per account

The Cherubini cloud allows **only one active session per account**. When Home Assistant signs in, the app on your phone is signed out, and the other way round.

- If you still want to use the app, create a **second account** for Home Assistant and give it access to your home from the app.
- If you only use Home Assistant, you can use your main account and simply stop signing in from the app.

When the app takes the session back, the integration signs in again on its next request. That signs the app out again.

## Installation

### Marketplace (recommended)

1. In Home Assistant go to **Settings → Marketplace**.
2. Click **Add from link** in the top right corner.
3. Paste `https://github.com/romarcis/ha-cherubini-cloud` and click **Add**.
4. Open **Cherubini Cloud** and install it.
5. Restart Home Assistant.

Updates then show up in the Marketplace like for any other item.

### Manual

1. Download the latest release and copy the `custom_components/cherubini_cloud` folder of this repository into the `custom_components` folder of your Home Assistant configuration.
2. Restart Home Assistant.

## Setup

1. Go to **Settings → Devices & services → Add integration** and search for **Cherubini Cloud**.
2. Enter the **username** and password of your BT Remote / Meta account.
   - The username is **not** your email address. In the app open **User profile** and look under **Access data → Username**. It looks like `vrt@admin1234`.
3. Pick the motors to add.
   - Motors are found from the status the cloud has stored for your account. If the list is empty, move the motor once from the app (or with its remote) and try again.
   - You can also type the motor id by hand. It looks like `CHD-A1B2-C3D4-E5F6`, which is the motor MAC address (`A1:B2:C3:D4:E5:F6`) with a `CHD-` prefix. Your router's device list shows the MAC address; the manufacturer is usually listed as *Espressif*.
4. Choose the **type** and the **motor model**.
   - **Awning**: the motor's fully rolled-up position is reported as *closed*.
   - **Roller shutter**: the fully rolled-up position is reported as *open*.
   - If you don't know the model, leave **Ora Wi-Fi**.

You can change type and model later, add a motor by id, or remove a motor, from **Configure** on the integration card.

## How it works

- Positions follow the Home Assistant convention: **0 % = closed, 100 % = fully open**.
- The position is read from the cloud every 2 minutes.
- After a command the integration reads it every 5 seconds until the motor reaches its target, for up to 2.5 minutes. While moving, the cover shows *opening* or *closing*.
- All commands go through `https://chcloud.it`. If the Cherubini cloud or your internet connection is down, the motor can't be controlled from Home Assistant. The motor exposes no local interface on the network.

## Voice assistants

The covers are normal Home Assistant entities. You can expose them to Assist, Alexa or Google Home in the usual way, for example with Home Assistant Cloud or a Matter bridge. Then say *"open the awning"* or *"set the awning to 50%"*.

## Troubleshooting

- **The app keeps signing me out**: this is the one-session limit described above. Use a separate account for Home Assistant.
- **Commands are accepted but the motor doesn't move**: check the motor model in **Configure**. Also check that the motor id matches the one shown in your router (MAC address).
- **No icon on the integration card**: integration icons shipped with custom integrations need Home Assistant 2026.3 or newer.
- **Debug logging**: add this to `configuration.yaml` and restart:

  ```yaml
  logger:
    logs:
      custom_components.cherubini_cloud: debug
  ```

## Credits

Protocol details were worked out from the Android BT Remote / Cherubini Meta app for interoperability.

## License

[MIT](LICENSE)
