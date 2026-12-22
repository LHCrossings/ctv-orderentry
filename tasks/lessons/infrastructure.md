# Lessons — Infrastructure (network, recorder, PowerShell, deploy)

Full text of each lesson, unchanged from `tasks/lessons.md` (split 2026-12-22). The short rules are in `tasks/lessons.md`.

---

## A Slow Path Was Blamed on the One Hop That Differed From the Fast Control — but the Slow Transfers Already Ran on the Fast Control's Hop; Name a Hop Only After a Test That Moves ONLY That Hop, and Measure Loss From the Sender Before Reading Throughput

**Session:** Lee, "FTP from the Datamover to ADSRV01 is slow again" (2026-11-09/10)

**Rule:** Pushes into the office through the BGW210 port forward ran 6-11 Mbit/s while an S3
download into the same box ran 290 Mbit/s, so I named the port-forward path. Lee pointed the
FTP client at ADSRV01's Tailscale IP: same speed. The discriminator had been in the FileZilla
log all along: the client is in ACTIVE mode (PORT), so every slow data channel was opened by
ADSRV01 OUTBOUND, exactly like the fast S3 download; the forward was never on the slow path.
The reading that fits every observation is one-direction packet loss between EC2 us-west-2 and
the AT&T circuit (sender `netstat -s` during a push: 0.8-0.95% retransmits vs 0.03% idle; TCP
at 29 ms and 1% loss is 5-10 Mbit/s), which S3 traffic does not cross. Same family as 9/15
("reproduce before naming the actor") and 8/7 ("pull a known-good peer as a control").

**How to apply:**
1. Before naming a hop, list every element on the slow path and the fast control and check
   which actually differ; a difference that is NOT on the slow path (the forward here) cannot
   be the cause. Read the protocol's direction (PORT vs PASV, who connects to whom) first.
2. A throughput number at a known RTT is a loss measurement in disguise: compute the loss
   that would produce it (`1.22*MSS/(RTT*sqrt(p))`) and then MEASURE it at the sender
   (`netstat -s -p tcp` deltas around the transfer, with an idle baseline), before and instead
   of more throughput runs.
3. When ICMP is blocked both ways (EC2 egress, BGW210), say the lossy hop cannot be located
   from here; do not pick one.
4. **Same night, second wrong actor:** the "carrier path" reading died the moment a second
   office host was used as the control: pushes into EDIT-04 over the same circuit, same minute,
   same tunnel ran 134-234 Mbit/s while ADSRV01 took 6 Mbit/s at 1% retransmits. Before naming
   anything upstream of a building, push into a SECOND host in that building. Two controls
   (a different source, a different destination) are the minimum before a path diagnosis.

---

## A Fix Keyed on the EVENT That Was Seen (a Reconnect) Misses the Same DAMAGE From Another Cause — Key the Split on the Damage Itself, and Measure the Position of a Loss Before Naming Its Source

**Session:** Lee, Jenna's "another file flashing black, the 7 AM file" (11/1 07:00) three days after the reconnect split (2026-11-02)

**Rule:** The 10/30 fix split a recording at every RELAY EXIT, because the 0800 join was the
only damage seen. 11/1 07:00 had no reconnect (no "relay exited" line 01:46-12:12) and zero
SRT drops (relay log 69 bytes), yet the recorder's ffmpeg log carried 16 "Packet corrupt
(stream = N, dts = D)" lines and the hour's AAC took the re-encode path; the decoder errors
sit at 174.4 s and 178.9 s of the file and the 0.5 s keyframe cadence has holes 174.6-181.1 s
= 07:02:54-07:03:00, the seconds the 0600 remux finished on the same single HDD. Same shape
as the join (GOPs referencing pictures not in the file), different trigger; the split never
fired. The recorder's log already named every such event with a source-clock dts; nobody
read it. Two wrong turns on the way: decoding the mp4's AUDIO to place the damage (the mp4's
AAC was re-encoded, so it is clean by construction; only the stream-copied video keeps the
damage), and `@($sec, $sec + $wrap, $sec - $wrap)` in PowerShell (the comma binds tighter
than + and -, so it is an array minus a number; the remote self-test caught it, the syntax
check did not).

**How to apply:**
1. A guard against a damage shape keys on the DAMAGE (here: the demuxer's own "Packet
   corrupt" lines), not on the one event that produced it last time. `Read-LossEvents`
   collects every dropped packet's dts each loop; `Remux-Closed` cuts the segment into
   pieces around each burst (`tests/unit/test_video02_recorder_instream_loss.py`).
2. Place a loss in TIME before naming its cause: position in the file (showinfo pts before
   the first "corrupt decoded frame", the keyframe-cadence holes) + the segment's start = a
   wall time to put next to the logs of everything else that ran (remux end 07:02:59). One
   data point at a 5%-of-the-hour position is a lead, not a verdict: the new loss line logs
   the wall time and the last remux window so the next incidents decide it.
3. To place damage, decode the track that was stream-COPIED; a re-encoded track has no
   errors left to find. Kill the long full decode before starting a cheaper probe, or they
   share one HDD and both crawl (the classifier refused the kill; 40 min lost).
4. A piece cut from a `.ts` with `-noaccurate_seek -ss` opens on the IDR; the same cut from
   an mp4 keeps discard-flagged pre-roll in front of it. Repair through a `.ts`, as the
   recorder does.
5. SRT latency is not a lever here: it is 8 s and the relay reports zero drops; a loss that
   never entered SRT (or happened after it) cannot be recovered by waiting longer.

---

## A Post-Push Deploy Hook Races GitHub Replication — Verify the Pulled HEAD IS the Pushed Commit

**Session:** WorldLink Rotation deploy (2026-09-07)

**Rule:** `post_push.sh` fired the instant `git push` returned; the Windows pull and the Jumpbox
pull both answered "Already up to date" at the OLD commit (GitHub had not yet served the new
one), the script saw two clean exits and stamped the new commit as deployed. The next manual
run said "already deployed" while nothing had moved. "The pull exited 0" is not "the host has
the code" — same family as the Finish/DAL rule: a verify must read back the value it meant to
write (here: `rev-parse HEAD == pushed head`), not a proxy for it.

**How to apply:**
1. `post_push.sh` now waits (≤30 s) until `git ls-remote origin main` shows the pushed commit,
   then requires the Windows checkout's HEAD and the Jumpbox `--- after:` line to equal it,
   retrying the Windows pull; a mismatch exits 2 and the state file does not advance.
2. If a deploy looks done but a host is behind: `echo <previous-hash> > .git/last-deployed`
   and rerun `scripts/deploy/post_push.sh`.
3. When `git push` itself hangs: probe with `/dev/tcp/github.com/22`; if open, retry with
   `GIT_SSH_COMMAND="ssh -o ConnectTimeout=20 -o ServerAliveInterval=10"` — that is what
   got the WL push through after four plain attempts timed out.

---

## A Recorder That Remuxes Erases the Evidence of Loss — Measure Packet Loss Where It Happens (the SRT log), Not in the File It Produced; and a 0-Byte Warning Log at Deploy Time Proves Nothing

**Session:** Lee, "why on video02 are the files still showing as .ts" (2026-10-15)

**Rule:** Every hour since 03:00 stayed `.ts` because the mp4 muxer refused the AAC track (damaged ADTS
frames). I spent three runs testing remux flags on the file, then counted transport-stream continuity
errors in the `.ts` and got ZERO for three damaged hours — the recorder is `-c copy` mpegts -> mpegts,
so it writes fresh continuity counters and the lost packets leave no trace in its output. The loss was
in the relay's own stderr all along (`SRT ... RCV-DROPPED n packet(s) ... ++SUPPRESSED: k`, 269 packets
in three episodes), a log I had looked at once when it was 0 bytes at 05:28 and then treated as "no
errors". The v3 remux was verified at 02:33 on an hour recorded before the loss began (03:53); the
verification was honest and still told nothing about the failure mode that arrived ninety minutes later.
Lee's observation ("Memory's recordings off the relay all stutter") pointed at the relay, not the remux,
and arrived before I had the data.

**How to apply:**
1. When a file produced by a copy/remux stage looks damaged, measure at the INPUT of that stage: the
   receiver's own counters (SRT RCV-DROPPED, the demuxer's `Packet corrupt` warnings), never a scan of
   the output file — a remux normalises exactly the fields a loss would show in.
2. A warning-level log that is empty at deploy time is "nothing has gone wrong YET". Re-read every
   process's stderr when the first symptom appears, before testing fixes on the symptom.
3. The user's symptom from a SECOND consumer of the same stream (the Datavideo stuttering) is the
   discriminator between "my remux is wrong" and "the input is damaged" — ask for / use it first.
4. A transport fix (SRT latency 2 s -> 8 s) and a tolerance fix (AAC copy -> AC-3 fallback, hourly
   retry instead of every-minute) ship together, in one restart; the fallback must LOG which path it
   took (`audio: ac3 copy`) so the transport problem stays visible after the files look fine.
5. The auto-mode classifier refuses to pass a password through SSM, and refuses a base64 script blob
   as a secret: send scripts as plain-text here-strings, and design the integration without a stored
   credential (a task in the user's session) when the user offers one in chat; document the
   credential route for the user to run by hand.

## A Relay That "Copies" Through a Demuxer Is Not a Copy — Pass Bytes, Not Packets, to a Decoder You Do Not Control; and Exercise the RESTART Path Before Calling a Supervisor Done

**Session:** Lee, Phoenix SRT relay to the Datavideo — black, then frozen, then black (2026-10-15)

**Rule:** `ffmpeg -c copy` from SRT to UDP still demuxes and remuxes: the h264 parser split each
interlaced frame into two field packets and invented a PTS for the second (Phoenix sends it with
none), and the Datavideo's Pi hardware decoder froze on it while every desktop decoder shrugged.
Two more remux variants (`+noparse+nofillin`) only changed the failure mode. The fix that worked
first time was to stop interpreting the stream at all: read the SRT payload as opaque 1316-byte
blocks (`-f rawvideo -video_size 1316x1`) and write them verbatim (MD5-identical on a 93 MB file).
Second defect in the same script, caught only by reading status.json: PowerShell variables are
case-insensitive, so `$relay = Start-Relay` overwrote `$Relay` (the URL) and the first automatic
relay restart would have launched ffmpeg with a Process object as its UDP target. First start was
fine; the supervisor's whole purpose is the second start.

**How to apply:**
1. When a downstream device decoded the ORIGINAL stream fine, the relay must deliver the original
   bytes; prove it with a hash of a pass-through, not with "ffprobe says it's valid". Offline tests
   on files that already went through the suspect remux prove nothing (my "noparse" test did).
2. A supervisor script is tested by killing its child and watching it come back, in a scratch run,
   before it goes live. In PowerShell never reuse a name across cases (`$Relay`/`$relay`).
3. When the user says "picture is black" → "frozen" → "black", stop iterating muxer flags: three
   different failure shapes from one decoder is the signature of "the stream is wrong for it", and
   the byte-exact path is one experiment, not ten.
4. **Recurrence (thumb.ps1, 2026-10-18):** `$Meta` (the live.json path) and `$script:meta` (the
   status hashtable) were ONE variable, so every status write since 10/15 landed in
   `C:\Windows\System32\System.Collections.Hashtable`; nobody noticed because the HTTP side
   serves the in-memory copy. Found only because the audio-meter deploy printed "live.json" and
   got nothing. The 10/15 lesson was written the same night the file was; a rule in prose did
   not reach it. Now pinned: `tests/unit/test_video02_ps1_names.py` reads every recorder
   script and fails on two spellings of one name (case-folded), and on an automatic variable
   used as a parameter. Second trap the same deploy: PowerShell 5.1's
   `ConvertTo-Json -InputObject @($list)` fails with "Argument types do not match"; pass the
   List itself (`-InputObject $list`), which also keeps a one-element list a JSON array.

## A Liveness Rule Keyed on Elapsed Time Fires During the Very Gap It Should Survive — "Closed" Is a Structural Fact (Next Segment Exists / Process Dead), Never a Timestamp Age

**Session:** Lee, Phoenix SRT team feedback (2026-10-16); found while probing the NAS for day folders

**Rule:** `record.ps1` treated a `.ts` "not written to for 90 s" as a closed hour and remuxed it.
The relay dropped seven times on 10/15; each reconnect paused writes for more than 90 s, so the
live hour was remuxed at 38 and 40 minutes, copied to the NAS under the full hour's name, and
replaced an hour later by the real remux (the log shows `Phoenix_20261015_1600.mp4` archived three
times at 1,410 / 1,457 / 2,219 MB). An editor pulling the file in between got a partial hour that
looked complete. Nobody reported it; it was in plain sight in a log I read for another reason.

**How to apply:**
1. A "finished / closed / done" test keys on a fact that cannot be true while the thing is still
   live: the muxer opened the NEXT file (clock-named, so the newest name is the live one), or the
   writing process has exited. Elapsed time since the last write is a stall signal, not a close
   signal; the stall guard already owns it.
2. When a vendor connection reconnects, every rule that keys on "quiet for N seconds" fires at
   once; grep the loop for `AddSeconds(-` / `AddMinutes(-` after any reconnect incident.
3. Read the archive/copy log for the same name appearing twice at different sizes; that is the
   signature of a partial that was later replaced, and the window between the two lines is
   when a consumer could have taken the bad copy.
4. Verify the fix on the restart you have to do anyway: after the swap the old hour's segment
   must remux within one loop and the new segment must stay untouched (2100 -> mp4 in 69 s,
   2120.ts live), which exercises both branches of the new rule.

## A Fallback Track Was Verified by Exit Code, Never by LISTENING — the AC-3 "Backup" Was Digital Silence, and 15 Hours Shipped Mute

**Session:** Lee / Maija, "no audio on most of the recordings from Phoenix TV" (2026-10-17)

**Rule:** On 10/15 the mp4 remux fell back to copying the stream's AC-3 track whenever the AAC
had a damaged frame, on the strength of "the AC-3 copied clean" (ffmpeg exit 0, full duration).
Nobody measured it. The AC-3 is -91 dB end to end (three whole hours and the live stream),
so every hour that took the fallback was silent: 14 of 24 on 10/16, every other hour on
10/17. The damage itself had moved: zero SRT packet loss since 8 s latency, but each of
Phoenix's ~10 reconnects a day joins the stream mid-frame, one torn ADTS frame makes mp4
refuse the whole AAC track, and the "ac3 copy" path took over. Same family as 9/14 ("validate
a rule against the AIRED oracle") and 10/15 ("a 0-byte warning log proves nothing"): a
success message on a write is not the thing the consumer needs. The source .ts for those 15
hours was deleted after the remux, so the audio is unrecoverable.

**How to apply:**
1. A media fallback is verified by the PROPERTY the consumer needs: run `volumedetect` (or
   look at the picture) on the fallback's output before calling it a fallback. "Copies clean"
   and "full duration" are container facts; silence satisfies both.
2. When a fix keeps a damaged primary and a fallback, log which path each hour took AND keep
   the fallback's output distinguishable at a glance (the `audio:` label in the recorder log
   was the only thing that made the 10/17 diagnosis a one-query job). Better: re-derive the
   good track (decode the damaged AAC with errors ignored, re-encode) rather than switch to
   a track whose content was never checked.
3. Reproduce the damage before testing a repair: a .ts spliced at two 188-byte boundaries
   reproduced "aac copy refuses the hour" exactly, and showed the re-encode keeps sound
   across the join, in one SSM command. Testing remux flags on undamaged files proves nothing.
4. Never name a PowerShell function parameter `$args` (third time: thumb.ps1 10/16, the
   damaged-sample test harness 10/17 ran every ffmpeg with an empty argument list).

## A PowerShell Wrapper Around a Native Command Is Tested on the REAL Stream — `&` + `2>&1` Turns Harmless stderr Into "Failure", and `$args` Is Not Yours to Name

**Session:** Lee / Maija, Phoenix confidence monitor first frame (2026-10-16)

**Rule:** `thumb.ps1` called ffmpeg with the call operator and `2>&1 | Out-String`; ffmpeg's
harmless mid-GOP "no frame!" lines came back as PowerShell error records, the one-line reason
regex matched the "+ $err = & $FFmpeg -loglevel error ..." position line, and every grab was
reported failed for twenty minutes while the tap was fine (and the output name `live.jpg.part`
gave ffmpeg no format to guess). My test harness then used `$args` as a parameter name, which
PowerShell reserves, so three tests ran with an empty argument list and printed "exit after
0 s". Same family as the 10/15 `$Relay`/`$relay` case-insensitivity trap.

**How to apply:**
1. Run a native tool from PowerShell with `Start-Process -PassThru -Wait -RedirectStandardError
   <file>` and judge by `$p.ExitCode` + the output file's size; read the stderr file for the
   reason. Never parse `2>&1` of a tool that writes warnings to stderr.
2. Give ffmpeg an explicit muxer (`-f image2 -update 1`) whenever the output name does not end
   in a media extension (temp `.part` files).
3. Never name a PowerShell parameter or variable `$args`, `$input`, `$error`, `$matches`, or
   any other automatic variable; a wrong name here fails silently with "0 s" runs.
4. The grab could only be tested once the tap existed; stage the service early, but the
   first REAL frame is the acceptance test. Look at the picture.

## A Stream Copy Carries the Source's Torn Join Into Every Container — and a Decoder Poisoned at a Join Fails for the REST of the File, So Compare Decoders by Thread Count, Not by Eye

**Session:** Maija/Jake via Lee, Phoenix_20261030_0800 "random black flashes in EDIUS from the middle to the end, VLC fine, HandBrake fixes it" (2026-10-30)

**Rule:** The hour had one Phoenix reconnect (08:12). The recorder kept writing the same .ts across
it, so the file carried a field cut off at slice 11 of 28, two P-fields of the NEW session that
reference pictures not in the file, then the first IDR; the remux (`-c copy`) wrote the same three
fields into the mp4 with their timestamps squashed. ffmpeg's decoder with frame threads then
reported "corrupt decoded frame" on every THIRD frame for the remaining 47 minutes (28,299 lines);
with `-threads 1` the only errors were at the join. The post-join stream is clean; the damage is
decoder STATE poisoned by the join, carried by whichever thread/context decoded the junk — which is
exactly what an editor's decoder showing black "from the middle onward" looks like. VLC conceals,
HandBrake decodes with libav error concealment and writes new frames, so both "fix" it. Lee's
proposed .ts backup would hold the same bytes. Established by: packet timeline (one +1/+1/+530
anomaly), odd field count, SPS/PPS identical, slice-header walk at the join, full decode with
per-frame timestamps, then the 1-vs-6-thread control.

**How to apply:**
1. A reconnect/restart never lands INSIDE a file: close the segment on relay exit, let a fresh
   recorder open the next file on its first keyframe (copy mode drops leading non-keyframes), and
   trim the cut segment to its last keyframe at remux (`Mark-CutTail`, `Last-KeyframeSeconds`,
   `-to`; `tests/unit/test_video02_recorder_reconnect_split.py`). One reconnect = one extra file.
2. "Plays fine in VLC" is not "the stream is fine": run a full decode with `showinfo` so every
   error has a timestamp, and when errors are periodic, rerun the window with `-threads 1`; a
   count that drops to the join alone is a poisoned-state signature, not stream damage.
3. `-ss` on an mp4 lands on the keyframe BEFORE the target when reordering is in play and keeps
   the skipped samples as discard-flagged pre-roll (still decoded by every player); verify the
   first packet's SIZE/flags against the packet list, and use `-noaccurate_seek -ss <a bit later>`
   to start exactly on the intended IDR. `-to`/`-t` on a stream copy compare DTS, not PTS.
4. The ffmpeg CLI's `trace_headers` at `-loglevel trace` on a 2 GB mp4 runs for 20+ minutes
   because the mov demuxer logs its whole index; cut a few seconds to annexb and parse the slice
   headers (first_mb, frame_num, field/bottom, idr_pic_id, poc) yourself — 28 slices per field,
   a truncated field shows as fewer.

