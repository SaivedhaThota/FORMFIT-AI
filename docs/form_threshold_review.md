# Form-check thresholds vs real camera data

For Tejaswini (form checkers), with notes for the analyzer owner. Reviewed 20 December 2026.

## Message to send

> Hi Tejaswini! In a live test, 5 full push-ups were all flagged "Fully extend your arms at the top". Your checker logic works as designed, but its angle doesn't line up with the rep counter: a rep counts once the smoothed elbow reaches 160°, and `LOCKOUT_ANGLE` is 165°, so an arm that reads 160–164° on camera always counts and always fails. Curls have the same gap (counted at 150°, checked at 160°).
>
> I haven't touched your files. For now `pipeline.py` sets push-up lockout to 160° and curl extension to 150° on its own copies of the checkers. That stops the false flags, but it also means those two checks never fail on a counted rep, so we need proper values. Could you look at the suggested numbers in `docs/form_threshold_review.md`? Some only work if the analyzer angles change too. The most urgent other item: one noisy frame can fail a whole squat.

## What happened to the 5 push-ups

- The counter adds a rep when the push-up analyzer reports "Up", which needs a smoothed elbow angle of **at least 160°**. All 5 reps counted, so all 5 got there.
- The checker then wants **at least 165°**. All 5 failed, so none reached it while the checker was watching.
- The checker does **not** stop when the rep is counted. It keeps watching "Up" frames until the angle reaches 165°, 10 frames have passed, or the next rep starts.

The 5° gap alone is enough to explain the result. In simulation, reps peaking at 161° or 163° gave 5 counted and 5 flagged; at 166° all 5 passed. Timing can add to it (see Push-up). The live report has no per-frame angles, so the real peaks are unknown.

## Summary

Angles are the 5-frame average the analyzers produce, except the lunge checker's front knee, which is unsmoothed.

| Exercise | Counter needs | Checker needs | Counted, but always flagged | Can a correct rep pass? |
|---|---|---|---|---|
| Push-up | ≤100°, then ≥160° | ≤95°, then ≥165° | bottom 95–100°, top 160–165° | Often not |
| Bicep curl | ≤60°, then ≥150° | ≤50°, then ≥160° | top of curl 50–60°, arm down 150–160° | Not reliably |
| Squat | ≤100°, then ≥160° | ≤110° | none | Yes, but one noisy frame can fail it |
| Lunge | **average** knee ≤100°, then ≥155° | **front** knee ≤110° | front knee above 110° with a deeper back knee | Usually |

## Suggested values

The counter should be **looser** than the checker. Then an imperfect rep still counts and gets a useful tip, and a good rep can pass both.

| Exercise | Analyzer: deep / straight | Checker: deep / straight |
|---|---|---|
| Push-up | ≤105° / ≥150° (now 100 / 160) | ≤95° / ≥155° (now 95 / 165) |
| Bicep curl | ≤65° / ≥145° (now 60 / 150) | ≤55° / ≥155° (now 50 / 160) |
| Squat | ≤115° / ≥155° (now 100 / 160) | ≤105° (now 110) |
| Lunge | average ≤110° / ≥150° (now 100 / 155) | front ≤105° (now 110) |

These are starting points based on the 150–165° range we expect for straight arms, not on measurements. Please check them against recorded angles before settling. The analyzer and checker values should change together.

## Push-up

1. **Thresholds.** Counter: ≤100° then ≥160°. Checker: depth ≤95°, lockout ≥165°.
2. **When each rule is checked.**
   - Body line: every moving frame; must be wrong for 5 frames in a row.
   - Depth: the lowest angle of the rep, shown on the way up and settled at the end.
   - Lockout: the highest angle over at most 10 "Up" frames, about 0.3 s at 30 fps or 0.7 s at 15 fps. It ends early if the next rep starts.
3. **Can a correct rep pass?** Only if the arm reads 165° or more. Two cases fail even then:
   - *Slow lockout:* the arm passes 160°, then takes more than 10 frames to reach 165°.
   - *Fast reps without a pause:* the average of 5 frames trims the peak. In simulation at 15 fps, with 1.5 s reps and a true 168° peak, 4 of 5 were flagged. At 25 fps all 5 passed.
   - If the arm peaks **below 160°, the rep isn't counted at all**. Only the analyzer can fix that.
4. **Recommendation.** Lockout 155° together with analyzer "Up" at 150°. Raise `TOP_FRAMES` to about 20, or use a time limit so it doesn't depend on fps.

## Bicep curl

1. **Thresholds.** Counter: ≤60° then ≥150°. Checker: curl ≤50°, extension ≥160°.
2. **When each rule is checked.**
   - Elbow drift and body swing: every moving frame; 5 frames in a row.
   - Curl height: the lowest angle of the rep, shown on the way down.
   - Extension: the highest angle over at most 10 "Extended" frames, or until the next curl starts.
3. **Can a correct rep pass?** Not reliably. There is a 10° gap at both ends: in simulation, reps that curled to 52–59° or extended to 152–158° were all counted and all flagged. Fast reps lose a few more degrees to averaging.
4. **Recommendation.** Curl 55°, extension 155°, `BOTTOM_FRAMES` about 20, with the analyzer at 65° / 145°.

## Squat

1. **Thresholds.** Counter: ≤100° then ≥160°. Checker: depth ≤110°.
2. **When each rule is checked.**
   - Lean, knees-in and balance: moving frames below 150° (knees-in below 140°, balance below 120°).
   - Depth: the lowest angle, settled on the first "Standing" frame. There is no straight-leg rule, so nothing can close too early.
3. **Can a correct rep pass?** Yes on depth. The problems are elsewhere:
   - **The depth tip never reaches the user.** A counted squat has already passed 100°, so it can't fail 110°. A 101–110° squat is "good" to the checker but not counted, and a shallower one is flagged but not counted, so the dashboard drops it.
   - **One noisy frame fails the rep.** Lean and knees-in are recorded immediately; the other checkers wait for 5 frames. A single bad frame failed an otherwise clean squat in simulation, for each rule.
   - **Knees-in needs a front view**, but knee angles read best from the side, and the dashboard now recommends the side. Side-on the two ankles are close together, so the ratio becomes noisy. The check is only skipped when they are less than 2% of the frame width apart.
4. **Recommendation.** Depth 105° with the analyzer at 115°. Require 5 frames in a row for lean and knees-in. Skip knees-in unless the ankles are clearly apart, for example 10% of the frame width.

The squat analyzer also needs both legs visible. From an exact side view the far leg may be hidden, which pauses counting; turning slightly towards the camera helps.

## Lunge

1. **Thresholds.** Counter: the **average of both knees** ≤100° then ≥155°. Checker: **front knee only** ≤110°.
2. **When each rule is checked.**
   - Lean and knee past toes: every moving frame; 5 frames in a row.
   - Depth: the lowest front-knee angle, settled on the first "Standing" frame. There is no straight-leg rule, so nothing can close too early.
3. **Can a correct rep pass?** Usually. The two modules measure different things, though:
   - Front 112°, back 85°: counted, then flagged "Go lower".
   - Front 90°, back 115°: good form, but **not counted**, because the average stays above 100°.
   - Staying in a split stance between reps may keep the average below 155°, so reps would not count.
4. **Recommendation.** Ideally count from the front knee too. Otherwise use average ≤110° / ≥150° in the analyzer and front knee ≤105° in the checker.

## Affects every exercise

- **The frame shape distorts angles.** Positions run from 0 to 1 in both directions, but the image is 640×480. A fully straight limb still reads 180°, but depending on how it is tilted, a true 160° can read 154–165° and a true 90° can read 74–106°. Multiplying x by width ÷ height before calculating angles fixes this in both the analyzers and the checkers. Do it **before** tuning the numbers.
- **Both sides are averaged.** From the side, the far arm or leg is partly hidden and estimated less accurately, yet it counts equally.

## What the pipeline does now

`CHECKER_SETTINGS` in `pipeline.py` changes these values on the dashboard's own checker objects. Your files and their defaults are unchanged.

| Checker | Setting | Yours | Dashboard |
|---|---|---|---|
| Push-up | `LOCKOUT_ANGLE` | 165 | 160 |
| Push-up | `TOP_FRAMES` | 10 | 20 |
| Curl | `EXTENSION_TARGET_ANGLE` | 160 | 150 |
| Curl | `BOTTOM_FRAMES` | 10 | 20 |

- With these angles a counted rep passes both straight-arm checks immediately, so **they currently can't catch a real short lockout**.
- The longer windows have no effect at these angles. They help slow lockouts once the angles go back up. They don't help when the next rep starts early.
- The depth gaps (push-up 95–100°, curl 50–60°) are still there.
- `main.py`, the OpenCV demo, creates its own checkers and still uses 165° and 160°.

Once the shared values are agreed, remove the matching entries from `CHECKER_SETTINGS`.

## How this was checked

The simulation ran the real analyzers, counter and checkers on generated reps: 3 seconds each at 25 fps unless stated otherwise. It shows how the thresholds interact, not how accurate MediaPipe is on a real person.

**Next step:** log the highest and lowest smoothed angle of each rep in the next live test, for at least two people, and set the final numbers from that.
