Makes 720p copies of the videos in your Jellyfin library, in HEVC, H.264 or AV1, with NVIDIA or Intel hardware acceleration. It watches the source folder and writes the smaller files to the destination folder. You choose the codec, the quality and the GPU.

## Show the copies in Jellyfin

Set **Destination folder as Jellyfin sees it** to the path of the destination folder inside your Jellyfin container. The app then writes a ` - 720p` link beside each original, and Jellyfin lists the copy in the title's Version menu. Leave it empty and the app only writes the files.

Changing the codec does not encode again what is already done. The image exists for amd64 only.

Configuration reference: https://github.com/GeiserX/quality-gate-encoder/blob/main/docs/configuration.md
