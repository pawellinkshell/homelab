---
name: hw-transcoding
description: Checks or restores Intel QSV hardware transcoding of Jellyfin - the render device dev0 of CT 101, group 992 and the playback settings in the Jellyfin panel; run when the jellyfin container does not start for lack of /dev/dri/renderD128, transcoded playback fails or the processor does the transcoding, or CT 101 was rebuilt.
---

# Procedure: hardware transcoding

Unit of work: `devices` and `group_add` of `jellyfin` in `.ai/modules/jellyfin/kod/docker-compose.yml`, the device `dev0` of CT 101 (host setting) and the panel settings kept in `config`. Module card: [card.md](@/card.md); host: [CT 101](okf:infra/compute/docker).

## When
- The container does not start (no `/dev/dri/renderD128`), a film that needs transcoding does not play, or CT 101 was rebuilt or restored. [`.ai/modules/jellyfin/kod/README.md` „Przekodowanie sprzętowe”, „Wdrożenie”]

## Steps
1. Look first: `ssh pve-op diag 101 docker` (container names, images, state).
2. The device of CT 101 is `dev0: /dev/dri/renderD128,gid=992,mode=0660` (992 = group `render` in CT 101). [`.ai/infra/nodes/lenovo/kod/README.md` „Urządzenie CT 101”]
3. If it is missing, the host change is `pct set 101 -dev0 /dev/dri/renderD128,gid=992,mode=0660` and `pct reboot 101`. It is a container change that restarts every stack of CT 101: ask the owner to run it over lane 3, at night, outside the backup window. [README; [compute](okf:infra/compute/docker) „Do”]
4. Panel (Administracja → Odtwarzanie → Transkodowanie): „Intel QuickSync (QSV)”, device `/dev/dri/renderD128`, hardware decoding of H.264, HEVC (also 10 bit), MPEG-2, VC-1, VP8, VP9 (also 10 bit). The settings live in `config` (in vzdump). [README]

## Check
- Play a file with a forced lower bitrate: the FFmpeg log shows `-init_hw_device vaapi=…renderD128` and encoder `h264_qsv`. [README „Test (2026-11-08)”]
- `python3 .ai/platform/services/smoke/kod/smoke.py jellyfin`.
