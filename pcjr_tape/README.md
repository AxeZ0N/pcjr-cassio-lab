# pcjr-cassio-lab

IBM PCjr cassette interface and FSK decoder CLI (`pcjr-tape` / `pcjr-cassio-lab`).

## User CLI Usage

### Offline Decode (`-i` / `--input`)

Decode a saved `tick,level` CSV capture and write the decoded output (preserving exact `\r` line endings when written with `newline=""`):

```bash
pcjr-tape -i capture.csv -o output.bas -y

```

* Omit `-y` / `--yes` to prompt before overwriting an existing `-o` / `--output` file.

### Live Capture & Decode (`--save`)

Trigger `SAVE` on the PCjr, cache raw capture ticks (`--raw-out`, or default `.dev_out/last_capture.csv` under `AppConfig.dev_out_dir`), and decode to `-o` / `--output`:

```bash
pcjr-tape --save PROGRAM_NAME -o output.bas -y

```

### Keystroke Injection (`--write`)

Send keystrokes to the PCjr, or pass `-` to read from `stdin`:

```bash
pcjr-tape --write '10 PRINT "HI"\r'
printf 'RUN\r' | pcjr-tape --write -

```

### Replay a Capture (`--replay`)

Decode a saved capture, rebuild each BIOS record with a fresh leader, sync,
CRC, and trailer, then play it into the PCjr cassette input:

```bash
pcjr-tape --replay capture.csv

```

The captured inter-record gaps and CRC bytes are preserved. Use
`--raw-timing` to replay the captured edge intervals unchanged for bench
debugging:

```bash
pcjr-tape --replay capture.csv --raw-timing

```

Playback uses `GpioConfig.playback_pin` (default 3) and requires
`pigpiod`. On the PCjr, run `LOAD "CAS1:NAME"` while the replay is playing.

## Developer Pipeline Debugger (`dev`)

Run stage-by-stage decoding from `-i` / `--input` (defaults to `last_capture.csv` in `dev_out_dir`):

```bash
pcjr-tape dev -i capture.csv --stop-after diffs

```

Supported `--stop-after` stages and their output artifacts in `dev_out_dir`:

* `diffs`: `diffs.txt` (pulse deltas)
* `blocks`: `blocks.json` (split blocks and lengths)
* `sync`: `synced.json` (header and data block pulse counts/data)
* `bytes`: `header.json` and `bytes_hex.txt`
* `data` (default): `decoded.bas`

Optional decoder overrides on `pcjr-tape dev`:

* `--min-pulse`, `--zero-min`, `--zero-max`, `--one-min`, `--one-max`, `--gap-threshold`, `--min-leader`
* `--lenient` (log warnings instead of raising `DecodeError` on leader/CRC mismatches)
* `-v` / `--verbose` for `DEBUG` logging

## Running Tests

```bash
uv run pytest

```
