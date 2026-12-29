#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
Usage:
  run_distros.sh [package_distros.py args...]
  run_distros.sh --pistorm [pistorm_image.py args...]

Environment:
  DISTRO_DATE            Release version. Defaults to today's date.
  DISTRO_OUT             Default output directory.
  DISTRO_ARCHIVE         Standalone archive preference: auto (prompt), 0 or 1.
  EMULATORS_ARCHIVE      Legacy standalone emulator archive preference.

--build-all reuses existing main, ECS, and Mini images, builds missing images,
and prepares listings before packaging all distributions.
Existing release output files are skipped, including their image preparation.
Image generation uses the configured AVSDEST, AVSTEMP, and build-cache paths.
Packaging staging, scratch images, and compressed releases use the output drive.
It asks only for the version and output directory at the start.

If stdin is interactive, the script prompts before packaging starts so the
release date and output directory can be confirmed or edited.
Standalone targets also ask whether to compress the release (default: no).
No keeps the release folder or raw disk image, depending on the target.
Pass --skip-archive or --archive to choose without a prompt.
Noninteractive standalone runs keep uncompressed output by default.
The legacy --skip-emulator-archive and --emulator-archive flags still work.
EOF
}

if [[ "${1:-}" == "-h" || "${1:-}" == "--help" ]]; then
  usage
  exit 0
fi

default_date="$(date +%Y.%m.%d)"
date_stamp="${DISTRO_DATE:-$default_date}"

# Remove the configured output argument so the prompted value is authoritative.
build_all=false
pistorm=false
explicit_output=""
package_args=()
all_packages=false
archive_choice_explicit=false
main_hdf=""
listings_dir=""
ecs_hdf=""
mini_hdf=""
output_dir="${DISTRO_OUT:-${AVSDEST:-$HOME/Developer/AV-Output}/distros}"
only_packages=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --pistorm)
      pistorm=true
      shift
      ;;
    --date-stamp)
      date_stamp="$2"
      shift 2
      ;;
    --output)
      explicit_output="$2"
      package_args+=("$1" "$2")
      shift 2
      ;;
    --build-all)
      build_all=true
      shift
      ;;
    --only)
      only_packages="$2"
      package_args+=("$1" "$2")
      shift 2
      ;;
    --main-hdf|--ecs-hdf|--mini-hdf|--listings-dir)
      case "$1" in
        --listings-dir) listings_dir="$2" ;;
        --main-hdf) main_hdf="$2" ;;
        --ecs-hdf) ecs_hdf="$2" ;;
        --mini-hdf) mini_hdf="$2" ;;
      esac
      package_args+=("$1" "$2")
      shift 2
      ;;
    --output-dir)
      if [[ $# -lt 2 || -z "$2" ]]; then
        printf 'error: --output-dir requires a path\n' >&2
        exit 2
      fi
      output_dir="$2"
      shift 2
      ;;
    --output-dir=*)
      output_dir="${1#*=}"
      shift
      ;;
    emulators|all)
      if [[ "$1" == all ]]; then all_packages=true; fi
      package_args+=("$1")
      shift
      ;;
    --skip-archive|--archive|--skip-emulator-archive|--emulator-archive)
      archive_choice_explicit=true
      package_args+=("$1")
      shift
      ;;
    *) package_args+=("$1"); shift ;;
  esac
done

if [[ "$archive_choice_explicit" == false && "$build_all" == false && "$all_packages" == false ]]; then
  case "${DISTRO_ARCHIVE:-auto}" in
    0) package_args+=(--skip-archive); archive_choice_explicit=true ;;
    1) package_args+=(--archive); archive_choice_explicit=true ;;
    auto) ;;
    *) printf 'error: DISTRO_ARCHIVE must be auto, 0 or 1\n' >&2; exit 2 ;;
  esac
fi

if [[ "$pistorm" == true && -n "$explicit_output" ]]; then
  output_dir="$(dirname "$(python3 build/user_paths.py "$explicit_output")")"
fi

if [[ -t 0 ]]; then
  printf 'Preparing distro packaging.\n'
  printf 'Release version [%s]: ' "$date_stamp"
  read -r input_date
  if [[ -n "$input_date" ]]; then
    date_stamp="$input_date"
  fi

  printf 'Output directory [%s]: ' "$output_dir"
  read -r input_output
  if [[ -n "$input_output" ]]; then
    output_dir="$input_output"
  fi

  output_dir="$(python3 build/user_paths.py "$output_dir")"

  if [[ "$build_all" == false && "$all_packages" == false && "$archive_choice_explicit" == false ]]; then
    while true; do
      printf 'Create a compressed release archive? [y/N]: '
      read -r archive_answer
      case "$archive_answer" in
        y|Y|yes|YES) package_args+=(--archive); break ;;
        ""|n|N|no|NO)
          package_args+=(--skip-archive)
          break
          ;;
        *) printf 'Please answer yes or no.\n' ;;
      esac
    done
  fi

  printf 'Using output directory: %s\n' "$output_dir"
  printf 'Using release version: %s\n' "$date_stamp"
  printf '\n'
fi

output_dir="$(python3 build/user_paths.py "$output_dir")"

if [[ "$build_all" == true ]]; then
  # Resolve once so every child receives the exact same destination, including
  # paths with spaces and a user-entered ~/ prefix. Never evaluate shell input.
  case "$output_dir" in
    "~") output_dir="$HOME" ;;
    "~/"*) output_dir="$HOME/${output_dir#\~/}" ;;
  esac
  mkdir -p "$output_dir"
  output_dir="$(cd "$output_dir" && pwd -P)"
  free_kb="$(df -Pk "$output_dir" | awk 'NR==2 {print $4}')"
  if [[ "$free_kb" -lt 23068672 ]]; then
    printf 'Building all the distros requires 22GB or more of free space in %s.\n' "$output_dir" >&2
    exit 1
  fi
  work_dir="$output_dir/.build"
  cleanup_distro_work() {
    local status=$?
    trap - EXIT
    printf 'Removing distro build workspace: %s\n' "$work_dir"
    if ! python3 -c 'import sys; sys.path.insert(0, "build"); from package_distros import cleanup_stage_dir; cleanup_stage_dir(sys.argv[1])' "$work_dir"; then
      printf 'error: could not remove distro build workspace: %s\n' "$work_dir" >&2
      status=1
    fi
    exit "$status"
  }
  trap cleanup_distro_work EXIT
  mkdir -p "$work_dir"
  export DISTRO_DATE="$date_stamp" DISTRO_OUT="$output_dir"
  build_dest="$(python3 build/user_paths.py "${AVSDEST:-$HOME/Developer/AV-Output}")"
  # Prefer configured images, then images from an earlier distro run on this
  # drive. Build only missing images and pass the selected paths to packaging.
  ensure_image() {
    local configured="$1" filename="$2" target="$3" variable="$4" selected
    if [[ -n "$configured" ]]; then
      configured="$(python3 build/user_paths.py "$configured")"
    fi
    selected="${configured:-$build_dest/$filename}"
    if [[ ! -f "$selected" && -f "$work_dir/images/$filename" ]]; then
      selected="$work_dir/images/$filename"
    fi
    if [[ -f "$selected" ]]; then
      printf 'Reusing image: %s\n' "$selected"
    else
      printf 'Building missing image in configured AVS locations: %s\n' "$selected"
      mkdir -p "$build_dest"
      "${MAKE:-make}" "$target" "DISTRO_DATE=$date_stamp" "DISTRO_OUT=$output_dir"
      if [[ ! -f "$selected" ]]; then
        printf 'error: %s did not create %s\n' "$target" "$selected" >&2
        return 1
      fi
    fi
    printf -v "$variable" '%s' "$selected"
  }
  wants_package() {
    [[ -z "$only_packages" || ",$only_packages," == *",$1,"* ]]
  }
  needs_package() {
    wants_package "$1" || return 1
    local filename
    case "$1" in
      amiga) filename="AmigaVision-Amiga-$date_stamp.img.xz" ;;
      amiga-ecs) filename="AmigaVision-Amiga-ECS-$date_stamp.img.xz" ;;
      pi) filename="AmigaVision-RPi-$date_stamp.img.xz" ;;
      pistorm-aga) filename="AmigaVision-PiStormAGA-$date_stamp.img.xz" ;;
      pistorm-ecs) filename="AmigaVision-PiStormECS-$date_stamp.img.xz" ;;
      mister) filename="AmigaVision-MiSTer-$date_stamp.7z" ;;
      emulators) filename="AmigaVision-Emulators-$date_stamp.7z" ;;
      mini) filename="AmigaVision-Mini-$date_stamp.7z" ;;
    esac
    [[ ! -f "$output_dir/$filename" ]]
  }
  if needs_package mister || needs_package emulators || needs_package amiga || needs_package pi || needs_package pistorm-aga; then
    ensure_image "$main_hdf" AmigaVision.hdf image main_hdf
  fi
  if needs_package amiga-ecs || needs_package pistorm-ecs; then
    ensure_image "$ecs_hdf" AmigaVision-ECS.hdf ecs-image ecs_hdf
  fi
  if needs_package mini; then
    ensure_image "$mini_hdf" AmigaVision-Mini.hdf mini-image mini_hdf
  fi
  if needs_package mister || needs_package emulators; then
    listings_dir="${listings_dir:-$(dirname "$main_hdf")/listings}"
    "${MAKE:-make}" distro-listings "AMIGAVISION_HDF=$main_hdf" "DISTRO_DATE=$date_stamp" "DISTRO_OUT=$output_dir" \
      "DISTRO_LISTINGS_DIR=$listings_dir"
  fi
  # Image building above keeps its native workspace/cache settings. Only the
  # packaging phase uses the selected output drive for default scratch files.
  mkdir -p "$work_dir/tmp"
  export TMPDIR="$work_dir/tmp" TMP="$work_dir/tmp" TEMP="$work_dir/tmp"
  package_args+=(--main-hdf "$main_hdf" --ecs-hdf "$ecs_hdf" --mini-hdf "$mini_hdf"
                 --listings-dir "${listings_dir:-$work_dir/listings}")
  # A complete distro run always publishes compressed release artifacts.
  package_args+=(--archive --emulator-archive)
  archive_choice_explicit=true
fi

if [[ ! -t 0 && "$build_all" == false && "$all_packages" == false && "$archive_choice_explicit" == false ]]; then
  package_args+=(--skip-archive)
fi

if [[ "$pistorm" == true ]]; then
  pipenv run python build/pistorm_image.py --date-stamp "$date_stamp" --output-dir "$output_dir" "${package_args[@]}"
else
  DISTRO_DATE="$date_stamp" pipenv run python build/package_distros.py --date-stamp "$date_stamp" --output-dir "$output_dir" "${package_args[@]}"
fi
