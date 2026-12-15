import json
import os
import subprocess
import time
from pathlib import Path
from google import genai
from google.genai import types

OUTPUT_DIR = Path("output")
SCENES_FILE = Path("scenes.json")


def generate_scene_video(client: genai.Client, prompt: str, aspect_ratio: str, out_path: Path) -> None:
    print(f"Generating scene: {out_path.name}")
    operation = client.models.generate_videos(
        model="veo-2.0-generate-001",
        prompt=prompt,
        config=types.GenerateVideosConfig(
            aspect_ratio=aspect_ratio,
            number_of_videos=1,
        ),
    )

    while not operation.done:
        time.sleep(10)
        operation = client.operations.get(operation)

    if not operation.response or not operation.response.generated_videos:
        raise RuntimeError(f"No video returned for prompt: {prompt}")

    generated_video = operation.response.generated_videos[0]
    client.files.download(file=generated_video.video)
    generated_video.video.save(str(out_path))
    print(f"Saved: {out_path}")


def merge_videos_with_ffmpeg(clip_paths: list[Path], final_output: Path) -> None:
    if not clip_paths:
        raise RuntimeError("No clips generated to merge.")

    list_file = OUTPUT_DIR / "clips.txt"
    with list_file.open("w", encoding="utf-8") as f:
        for clip in clip_paths:
            f.write(f"file '{clip.resolve().as_posix()}'\n")

    cmd = [
        "ffmpeg",
        "-y",
        "-f",
        "concat",
        "-safe",
        "0",
        "-i",
        str(list_file),
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        str(final_output),
    ]
    subprocess.run(cmd, check=True)
    print(f"Final video ready: {final_output}")


def main() -> None:
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY environment variable is missing.")

    if not SCENES_FILE.exists():
        raise RuntimeError("scenes.json not found.")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    data = json.loads(SCENES_FILE.read_text(encoding="utf-8"))
    aspect_ratio = data.get("aspect_ratio", "16:9")
    scenes = data.get("scenes", [])

    client = genai.Client(api_key=api_key)
    generated_clips: list[Path] = []

    for idx, scene in enumerate(scenes, start=1):
        prompt = scene.get("prompt", "").strip()
        if not prompt:
            continue
        clip_path = OUTPUT_DIR / f"scene_{idx:02d}.mp4"
        generate_scene_video(client, prompt, aspect_ratio, clip_path)
        generated_clips.append(clip_path)

    final_video = OUTPUT_DIR / "final_video.mp4"
    merge_videos_with_ffmpeg(generated_clips, final_video)


if __name__ == "__main__":
    main()
