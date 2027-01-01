import uuid

from camera_config import get_current_preset, read_config
from clip_db import insert_clip
from consts import CLIP_DIRECTORY
from ffmpeg_utils import run_ffmpeg
from video_utils import VIDEO_BUFFER_FILE
from audio_utils import AUDIO_BUFFER_FILE

ENCODE_TIMEOUT_S = 120


def encode_video(audio_start_time, video_start_time, video_duration):
    """Encode the buffered video and insert a clip row with empty snapshots.

    Returns the clip's filename and raises if anything goes wrong. Snapshot
    generation is expected to be kicked off by the caller.
    """
    cfg = read_config()
    clip_id = uuid.uuid4().hex
    filename = f"{clip_id}.mp4"
    output_file = f"{CLIP_DIRECTORY}{filename}"

    args = ['-r', str(cfg["fps"]), '-i', VIDEO_BUFFER_FILE]
    if audio_start_time:
        offset = audio_start_time - video_start_time
        if offset >= 0:
            audio_filters = [f'adelay={int(offset * 1000)}']
        else:
            # adelay refuses negative delays. This happens when the camera
            # delivers fewer frames than configured, so the video looks shorter.
            audio_filters = [f'atrim=start={-offset:.3f}', 'asetpts=PTS-STARTPTS']
        audio_gain = cfg.get("audio_gain", 1.0)
        if audio_gain != 1.0:
            audio_filters.append(f'volume={audio_gain}')
        args += [
            '-i', AUDIO_BUFFER_FILE,
            '-af', ','.join(audio_filters),
            '-c:a', 'aac', '-ac', '1',
        ]
        if video_duration:
            args += ['-t', str(video_duration)]
    args += ['-c:v', 'copy', output_file]
    run_ffmpeg(args, timeout=ENCODE_TIMEOUT_S)

    try:
        insert_clip(
            clip_id=clip_id,
            filename=filename,
            resolution_preset=get_current_preset(cfg),
            duration=video_duration,
        )
    except Exception:
        print(f"The clip was saved as {output_file} but won't be listed")
        raise
    return filename
