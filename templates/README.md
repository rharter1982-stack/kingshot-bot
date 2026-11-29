# Templates

Small PNG crops of buttons and icons from the game. The bot finds them on screen by image matching.
Capture them from your own emulator with:

```bash
python -m kingshot_bot capture popups/close_x          # drag a box around the button, press Enter
python -m kingshot_bot test popups/close_x             # check it matches (score should be > 0.85)
```

## Folders

| Folder | Purpose |
|---|---|
| `system/` | `home_anchor` (something always on the city screen, such as a bottom-bar icon), `logged_in_elsewhere` (the "account logged in on another device" dialog), `reconnect` (its button) |
| `popups/` | **Every** PNG here is treated as a "close this" button: close X's, "Later", "OK", the Cancel on the "exit game?" dialog. The bot taps them whenever it's lost. |
| `city/` | Things on the city screen: resource bubbles, alliance help bubble, idle training buildings |
| `nav/` | Menu buttons: daily tasks, mail, world map, search, city |
| `buttons/` | Generic buttons: claim, claim_all, confirm, train, gather, march |
| `map/` | World-map things |

## Tips

- Crop **tight**, but keep the part that's unique (the icon, not the background).
- Avoid parts that change: numbers, timers, animated glow.
- Capture everything at the **same emulator resolution** and set `vision.reference_width` to that width.
- **Never** put store/purchase/offer buttons in `popups/`. Use those packs' close X instead.
- Commit the PNGs so anyone using the same emulator resolution can reuse them.
