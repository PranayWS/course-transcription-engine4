from __future__ import annotations

import argparse
import uvicorn

from .course_sheet import CourseSheetConfig, build_course_sheet
from .transcriber import TranscriptionConfig, run_transcription


def main() -> None:
    parser = argparse.ArgumentParser(prog="course_engine")
    subparsers = parser.add_subparsers(dest="command", required=True)

    transcribe = subparsers.add_parser("transcribe", help="Transcribe videos from a GCS prefix")
    transcribe.add_argument("--project-id", required=True)
    transcribe.add_argument("--input-prefix", required=True)
    transcribe.add_argument("--audio-prefix", required=True)
    transcribe.add_argument("--transcript-prefix", required=True)
    transcribe.add_argument("--language-code", default="en-IN")
    transcribe.add_argument("--limit", type=int)
    transcribe.add_argument("--include-existing", action="store_true")
    transcribe.add_argument("--dry-run", action="store_true")

    sheet = subparsers.add_parser("build-course-sheet", help="Create a course CSV from transcript JSON files")
    sheet.add_argument("--transcript-prefix", required=True)
    sheet.add_argument("--output-uri", required=True)
    sheet.add_argument("--max-words-per-lesson", type=int, default=900)

    serve = subparsers.add_parser("serve", help="Run the transcription control-center web app")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8080)

    args = parser.parse_args()
    if args.command == "transcribe":
        run_transcription(
            TranscriptionConfig(
                project_id=args.project_id,
                input_prefix=args.input_prefix,
                audio_prefix=args.audio_prefix,
                transcript_prefix=args.transcript_prefix,
                language_code=args.language_code,
                limit=args.limit,
                skip_existing=not args.include_existing,
                dry_run=args.dry_run,
            )
        )
    elif args.command == "build-course-sheet":
        build_course_sheet(
            CourseSheetConfig(
                transcript_prefix=args.transcript_prefix,
                output_uri=args.output_uri,
                max_words_per_lesson=args.max_words_per_lesson,
            )
        )
    elif args.command == "serve":
        uvicorn.run("course_engine.app:app", host=args.host, port=args.port)
