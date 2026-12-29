# Which codecs play without a transcode

Checked in July 2026. A codec the playback device can't decode forces a transcode
on the media server, which is slow and lossy without a GPU there.

| Codec | Chrome/Edge desktop | Firefox | TVs |
|-------|--------------------|---------|-----|
| H.264 8-bit | ✅ universal | ✅ | ✅ |
| H.265/HEVC | 🔶 only with HW decoder; MP4/M4V/MOV container only; flaky on Linux | ✅ (recent) | ✅ most 4K models |
| AV1 | ✅ native (SW) | ✅ | 🔶 newer models only, look up the model |
| VP9 | ✅ | ✅ | ✅ most 4K models |

If a device that matters can't play AV1, encode as x265 10-bit (see `baseline.md`)
or keep the source.

## Through a media server
- The server's playback info shows whether a file plays directly or is transcoded, and why.
- **MKV in browsers**: Chrome plays MKV itself only since version 145. For older ones the server
  repackages it on the fly, which is cheap (no re-encode).
- **Several audio tracks** can push some web players to a transcode, whatever the codec.
- **ASS subtitles**: a web player that draws them as an overlay needs no transcode. Some TV apps burn
  them in, which does. That is the app's limitation, not the encode's fault.

## Through a download manager
Some quality profiles mark AV1 as unwanted because of random public rips. The manager would then
replace the user's own AV1 files, so exempt their release group there.
