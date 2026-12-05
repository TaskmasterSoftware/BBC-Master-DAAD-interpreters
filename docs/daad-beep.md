# BEEP on the BBC Master 128

`BEEP duration pitch` (opcode 64) now works in both language builds and all
three accepted DDB versions. Only the first argument supports ordinary DAAD
flag indirection. It is an action, so it sets ISDONE and continues at the next
CondAct. It neither consumes keyboard input nor modifies DAAD flags.

## Mapping

- **Duration:** DAAD units are 1/50 second. The process waits `2 × duration`
  centiseconds, using the existing MOS clock, including low-clock wraparound.
  The largest byte value waits 510 centiseconds. Zero is a silent no-op,
  not PAUSE 0's version-specific key wait or 256-centisecond delay.
- **Pitch:** DAAD 120 is middle C, approximately 261.6 Hz; 138 is A4,
  approximately 440 Hz. The BBC equivalents are 53 and 89. The conversion is
  `clamp(2 × pitch − 187, 0, 255)`, retaining half-semitone increments.
  BBC sound cannot reproduce the lowest/highest DAAD pitches: clamp them,
  rather than wrapping to an unrelated note. Ordinary notes are as accurate
  as the BBC MOS pitch table and sound generator, not mathematically exact.
- **Output:** MOS OSWORD 7, tone channel `&11` (channel 1, flush pending sound
  on that channel), amplitude −15, no envelope. Channels 0, 2 and 3 are not
  touched. Each call submits a finite note, never an indefinite tone.
- **Hardware timing:** MOS sound lengths use 1/20-second units, so the queued
  note length is `ceil(2 × duration / 5)` units. The interpreter waits the
  requested DAAD time; sound starts/stops according to the MOS sound service.
  Very short or back-to-back tones are consequently subject to native sound
  scheduling and 50 ms quantization. This is not a cycle-exact Spectrum beeper.

Pending word-buffer text is printed before submitting the tone. Clock and
sound calls share the existing OSWORD scratch; the original duration remains
available independently of that buffer. PAUSE and timed input use the same
unsigned elapsed-clock comparison without changing their semantics.

SFX and target-specific music/sound extensions are **not** implemented by BEEP.
The BBC mapping above is a native policy; no claim is made about undocumented
zero-duration or out-of-range behavior in each original platform interpreter.

## Evidence and tests

- [DAAD Ready manual](https://www.ngpaws.com/daadready/doc_en.html):
  duration in 1/50-second units.
- [MSX2DAAD CondAct reference](https://github.com/nataliapc/msx2daad/blob/master/src/daad_condacts.c):
  pitch encoding, including C4 = 120 and A4 = 138. This is reference evidence,
  not a copied sound routine or original Spectrum execution.
- [BBC Micro Music Masterclass, SOUND](https://stardot.org.uk/mirrors/www.bbcdocs.com/filebase/library/pubs/musicmasterclass/bbc_mm_01.htm):
  measured 261.625 Hz at pitch 53 and four BBC steps per semitone. Octave
  labels differ between references; use the physical frequency anchor.
- [OSWORD 7](https://beebwiki.mdfs.net/OSWORD_%2607) and
  [SOUND](https://beebwiki.mdfs.net/SOUND): control block and channel flags.

`tests/test_master128_beep.py` executes the assembled 6502 interpreter against
MOS stubs. It checks every pitch, every nonzero duration, zero, indirection,
both language profiles, V1/V2/V3 dispatch, action status, text ordering, clock
wraparound and mixing PAUSE with BEEP. The hardware sample builder is
`python3 -m tools.master128_beep_test`.

CPU tests observe valid sound calls and process timing, **not audible output**.
The user subsequently confirmed that the supplied BEEP test works correctly
with both the English and Spanish interpreters on their Master test setup.
This confirms the sample's audible behavior, not measured frequency accuracy
or exhaustive short-note scheduling.
Both builds retain the existing code/workspace limits; no reserve was enlarged.
