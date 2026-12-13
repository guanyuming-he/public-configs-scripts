| Key | Value | Windows | KDE | XFCE |
|---|---|---:|---:|---:|
| `appearance.color_scheme` | `"light"` or `"dark"` | Yes | — | — |
| `display.resolution` | object with `width`, `height`, optional `refresh_rate_hz`, optional `device_name` | Yes | X11 | X11 |
| `input.key_repeat_delay_ms` | integer milliseconds, 0–1000 | Yes (native steps) | X11 | X11 |
| `input.key_repeat_rate_hz` | integer, 1–50 | Yes (native range) | X11 | X11 |
| `sound.output_volume_percent` | integer, 0–100 | Yes* | Yes (PulseAudio/PipeWire `pactl`) | Yes (`pactl`) |
| `sound.output_muted` | boolean | Yes* | Yes (`pactl`) | Yes (`pactl`) |
| `notifications.enabled` | boolean | Yes (user toast notifications) | — | Yes (XFCE NotifyD) |
| `notifications.do_not_disturb` | boolean | — | — | Yes (XFCE NotifyD) |
| `power.display_timeout_minutes` | integer minutes; 0 means never | Yes (AC and battery) | — | Yes (AC blanking) |
| `power.sleep_timeout_minutes` | integer minutes; 0 means never | Yes (AC and battery) | — | — |

