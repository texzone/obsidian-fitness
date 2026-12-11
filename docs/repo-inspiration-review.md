# Repository Inspiration Review for Obsidian Fit

Status: Historical design review from before app v1.1.0; not a current feature specification
Last verified: 2026-12-10 (imported; external repository statistics are historical)
Authoritative sources: [Current app source](../internal/android-app/app/src/main/java/com/obsidianfit/app), [current catalog](../catalog.json), [metadata attribution](../LICENSES/README.md)


An evaluation of two public GitHub repositories against **Obsidian Fit** (our native Android Kotlin/Jetpack Compose gym app built for a beginner returning to a full commercial gym 3–4 days/week with an 84-exercise curated catalog and custom 3D Blender animations).

---

## Executive Summary

| Repository | Verdict | Best Value to Adopt | Biggest Reason Not to Adopt Wholesale |
| --- | --- | --- | --- |
| [`hasaneyldrm/exercises-dataset`](https://github.com/hasaneyldrm/exercises-dataset) | **Use text metadata selectively (offline/seed only); do NOT use its media** | MIT-licensed `data/exercises.json` (1,324 exercises) as a chat-expansion seed, search-synonym / sub-muscle tag reference, and optional Phase 2 text-only "Extended Reference" catalog (~300–400 cleaned commercial-gym records) | **Media is NOT MIT-licensed** (© Gym visual, 180×180 GIFs/JPGs, cloning grants zero reuse rights); dataset also lacks `difficulty`, `mechanic`, `sets/reps/rest`, and has duplicates & noisy muscle labels |
| [`remyhonig/obsidian-fitness`](https://github.com/remyhonig/obsidian-fitness) | **Borrow 5 high-impact UX & reliability patterns; skip the DSL/mascot/plugin architecture** | Zero-typing set logging (tap weight steppers + highlighted target-rep picker), timestamp-based rest timer + active-session autosave, lightweight double-progression "next session" nudges, clickable session history + monthly calendar, and optional 1-tap muscle-feel feedback | Tightly coupled to Obsidian Markdown vaults + an external ANTLR4 `fitness-dsl` compiler; pastel Duolingo styling, Gorilla mascot, and hidden `[i]` exercise media clash with our dark obsidian 3D-first beginner experience |

---

## 1. `hasaneyldrm/exercises-dataset`

### Repository Overview & Structure
- **Author / Purpose:** Hasan Emir Yıldırım (`hasaneyldrm`), exercise data layer behind the LogPress app (24.4k stars, last pushed July 2026).
- **Layout:** Minimal static dataset repo — `data/exercises.json` (~17 MB, 1,324 records), `data/exercises.schema.json` (JSON Schema Draft 2020-12), `images/` (1,324 × 180×180 `.jpg` thumbnails), `videos/` (1,324 × 180×180 `.gif` loops), `index.html` (client-side browser), `setup.html` (SQL/API wizard), `LICENSE`, and `NOTICE.md`.
- **Total Exercises:** **1,324** across 10 body parts (`upper arms`: 292, `upper legs`: 227, `back`: 203, `waist`: 169, `chest`: 163, `shoulders`: 143, `lower legs`: 59, `lower arms`: 37, `cardio`: 29, `neck`: 2).

### License & Legal Constraints (Critical)
- **Dual-regime license** (`LICENSE` + `NOTICE.md`):
  - **MIT License** applies **only** to code, tooling, dataset schema, exercise metadata, and instruction text/translations.
  - **Media Exception:** All files in `images/` and `videos/` are **© Gym visual** (`https://gymvisual.com/`), redistributed in that repo under separate written permission at 180×180 resolution only. `LICENSE` explicitly states: *"Cloning this repository does not grant you any license to the media; obtain your own from Gym visual."*
- **Implication for Obsidian Fit:** We can freely reuse `data/exercises.json` text fields under MIT (with MIT copyright notice), **never** copy or hotlink `images/` or `videos/`. Our custom Blender 3D MP4 loops + WebP thumbnails are already far higher quality (640×640, dark obsidian palette, exact muscle highlighting) and 100% owned by us.

### Schema & Data Quality Audit (Inspected Directly on `data/exercises.json`)

| Dimension | `hasaneyldrm/exercises-dataset` (1,324 records) | Obsidian Fit Curated Catalog (84 records) |
| --- | --- | --- |
| **Core Fields** | `id`, `name`, `category`, `body_part`, `equipment`, `target`, `muscle_group`, `secondary_muscles`, `instructions.<10 langs>`, `instruction_steps.<10 langs>`, `media_id`, `image`, `gif_url`, `attribution`, `created_at` | `id`, `name`, `muscleGroup` (8 split-aligned groups), `secondaryMuscles`, `equipment`, `difficulty`, `defaultSets`, `repRange`, `restSeconds`, `shortBlurb`, `formSteps` (Setup/Movement/Breathing/Avoid), `animationSpec` (32 `anatomyZones`), `video` (verified YouTube) |
| **Completeness** | 0 empty English instructions, 0 empty `instruction_steps.en` (4–11 steps, median 6; 36–147 words, median 79), 0 empty `secondary_muscles`, all 10 languages populated (repo description says 6, actual JSON has 10) | 100% populated across all 84 exercises + 84 bundled 3D MP4 loops & WebP thumbs |
| **Beginner Readiness** | **Missing** `difficulty`/`level`, `defaultSets`, `repRange`, `restSeconds`, `mechanic` (compound vs isolation), `force` (push/pull), and `tags` | Explicitly tuned for a returning beginner (`75 beginner`, `9 beginner-plus`), with sets, rep ranges, rest timers, and safety "Avoid:" cues |
| **Equipment Fit** | 1,217/1,324 map loosely to gym gear, but 107 use non-standard/specialty items (`band`: 54, `medicine ball`: 13, `rope`: 10, `roller`: 8, `resistance band`: 7, `bosu ball`: 3, `hammer`, `tire`, `skierg`, etc.) | 100% commercial-gym balanced: `dumbbell` (23), `machine` (22), `cable` (19), `bodyweight`/`bench` (9), `barbell` (7), `smith-machine` (4) |

**Specific Data Quality Caveats Found:**
1. **Redundant fields:** `category === body_part` on 1,324/1,324 records, and `muscle_group === secondary_muscles[0]` on 1,324/1,324 records (so `muscle_group` is actually the first synergist, not the primary muscle).
2. **Formatting & naming noise:** 100% of `name` values are all-lowercase (`"barbell bench press"`). Contains **6 exact duplicate names** (e.g., two `"lever chest press"`, two `"ez barbell spider curl"`), **33 gender-tagged variants** (`"(male)"`/`"(female)"`), **40 versioned variants** (`"v. 2"`, `"v. 3"`), and verbose names up to 66+ characters (`"exercise ball on the wall calf raise (tennis ball between ankles)"`).
3. **Unnormalized secondary muscles:** 40 distinct strings with synonym drift (`"shoulders"` 400 vs `"deltoids"` 28; `"trapezius"` 47 vs `"traps"` 33; `"abdominals"` 2 vs `"lower abs"` 1) and non-muscle labels (`"wrists"`, `"hands"`, `"ankles"`, `"groin"`, `"shins"`).
4. **Questionable primary target classifications:** Both `"barbell deadlift"` and `"barbell full squat"` are filed under `body_part: "upper legs"` with `target: "glutes"` (neither lists `quads` or `hamstrings`/`back` as primary target), and `"leverage machine"` covers wildly different commercial machines under one label.
5. **Catalog overlap with our 84 exercises:** Only **5/84** exact case-insensitive name matches and **69/84** fuzzy token matches (Jaccard ≥ 0.5). Fifteen curated staples (e.g., *Pec Deck Machine Fly*, *Chest-Supported Seated Row Machine*, *Reverse Pec Deck*, *Barbell Glute Hip Thrust*, *Forearm Plank*, *Bird Dog*, *Standing Cable Pallof Press*, *Captain's Chair Knee Raise*) either use different naming conventions (`lever ...`) or don't cleanly match.

### Concrete Recommendations for `exercises-dataset`
1. **Keep our 84 curated exercises front and center as the primary randomized workout pool.** Do **not** merge 1,324 uncurated exercises into `WorkoutSelectionEngine` — doing so would overwhelm a returning beginner, dilute our 3D animation coverage, and surface unsafe/obscure movements.
2. **Use `data/exercises.json` (MIT text only) in our chat-driven catalog expansion workflow.** When Ali asks in chat to add an exercise (e.g., "add cable pullover" or "add Hack Squat variant"), we can pull the baseline `target`, `secondary_muscles`, `equipment`, and `instruction_steps.en` from this dataset as a structured draft, then add our beginner sets/reps/rest/avoid cues, verify a YouTube video, and render a custom Blender 3D loop before syncing to GitHub.
3. **Borrow granular sub-muscle `target` tags & equipment aliases to upgrade `LibraryScreen` search and smart substitution.**
   - Adding a lightweight `targetMuscle` tag (e.g., `pectorals`, `lats`, `upper-back`, `quads`, `glutes`, `hamstrings`, `calves`, `anterior-delts`, `lateral-delts`, `rear-delts`, `biceps`, `triceps`, `abs`) + search synonyms (`"lever"` → `"machine"`, `"pec deck"` → `"fly"`, `"ez bar"` → `"barbell"`) lets Ali search more naturally and enables smarter **same-target / different-equipment swaps** when a machine is occupied in a busy commercial gym.
4. **Optional Phase 2 — Curated "Browse More" Reference Drawer (opt-in, not in default randomizer):**
   - If Ali wants an on-the-fly lookup for a random gym machine outside our 84 exercises, build a clean preprocessing script on the MIT JSON: strip `(male)`/`(female)`/`v. 2` duplicates, Title-Case names, filter to commercial-gym equipment, map to our 8 `muscleGroups`, drop media paths, and expose ~300–400 text-only "Reference" exercises in a secondary Library tab/toggle with a "Request 3D animation in chat" CTA.
5. **Note on `yuhonas/free-exercise-db` (Unlicense / Public Domain):** Worth noting that `remyhonig/obsidian-fitness` imports `free-exercise-db` (800+ exercises) instead, which *does* include `level` (`beginner`/`intermediate`/`expert`), `mechanic` (`compound`/`isolation`), and `force` (`push`/`pull`/`static`). If we want to replace the keyword heuristic in `WorkoutSelectionEngine.isCompound()` with structured metadata, `free-exercise-db` is a stronger metadata complement than `exercises-dataset`.

---

## 2. `remyhonig/obsidian-fitness`

### Repository Overview & Architecture
- **Author / Purpose:** Remy Honig (`remyhonig`), an Obsidian Community Plugin (TypeScript, React 19, Framer Motion, Storybook, Vitest) for mobile-first workout tracking. License file is `0BSD` (README & `package.json` state `MIT`).
- **Dual UI Architecture:** Contains both an older vanilla-DOM screen layer (`src/ui/screens/*`) and a newer React UI (`src/ui/react/*`, codenamed *"Brorilla"* with a Gorilla coach mascot) backed by `FitnessDomainAdapter` (`src/domain/fitness-domain-adapter.ts`).
- **Domain Engine:** Delegates schedule rotation, Training Maxes (TM%), and progression rules to a separate local sibling package `fitness-dsl` (ANTLR4 parser compiling declarative Markdown programs with `weeklyPattern` / `cyclePattern`, recovery windows, and `next_set` / `next_session` condition→action rules).
- **Storage:** Plain Markdown files in an Obsidian vault (`Exercises/`, `Programs/`, `Sessions/`) plus optional local JSON import of `free-exercise-db`.

### Feature-by-Feature Comparison vs. Current Obsidian Fit Android App

| Area | `remyhonig/obsidian-fitness` | Our Obsidian Fit Android App | Gap / Opportunity |
| --- | --- | --- | --- |
| **Set Logging Input** | **Zero-typing:** Compact weight steppers (`-5 / -2.5 / +2.5 / +5` or customizable `lb`/`kg` plate steps, long-press rapid repeat, `0` shown as `BW`) + 1–20 rep tap grid with target range highlighted in a band | `BasicTextField` (`MonoNumericInput` in `ActiveWorkoutScreen.kt`) requiring Android decimal keyboard typing for every edit | **High-value upgrade:** Typing with sweaty hands between sets is the #1 mobile gym friction point |
| **Rest Timer & Crash Safety** | `RestTimerManager` tracks wall-clock `endTime = Date.now() + duration`; `AutosaveManager` debounces session writes (2s) so app kills don't lose sets; records `actualRestSeconds` & `extraRestSeconds` | `ObsidianFitViewModel` uses a `while (remaining > 0) { delay(1_000L); remaining-- }` coroutine (drifts/pauses in Android Doze) and holds `activeSessionFlow` purely in memory until `finishAndSaveSession()` | **High-value upgrade:** Wall-clock timer (`SystemClock.elapsedRealtime()`) + Room draft session persistence prevents lost workouts |
| **Progression & Overload** | Rule-driven `next_set` & `next_session` feedback banners ("+2.5kg next session", green/amber/blue), multi-session streak indicators (`RuleProgressPill`), and per-exercise completion summary | Shows `"Last session: 90lb×10 · ..."` and pre-fills last session's weight/reps, but gives **no explicit weight-increase suggestion** or PR/overload celebration | **High-value upgrade:** A simple, zero-DSL **beginner double-progression nudge** directly implements our own `docs/workout-catalog.md` progression rule |
| **History & Analytics** | `HistoryScreen.tsx` has a **monthly calendar** with workout dots, date tap-to-filter, and clickable session cards opening `SessionDetailScreen` / `FinishScreen` (duration, exercises, sets, reps, max weight, volume) | `UpdatesHistoryScreen.kt` renders a flat list of non-clickable `HistoryCard` items (date, split name, exercise/set counts, volume) — no duration, no exercise breakdown, no calendar | **High-value upgrade:** Make history cards clickable into a Session Detail sheet + add a compact weekly/monthly consistency calendar strip |
| **Split Continuity & Recovery** | `HomeScreen` displays program cycle (`Day 1..N`), "X days ago" / "recover for ~1 day", done-today state, and active session timer in `TopNav` | `TodayScreen.kt` + `SplitRecommendationEngine.kt` already excels here: 48h/72h recovery rings, 4-day & 3-day rolling cadence, strict non-mixing 2-block flow, custom pair builder | **Already strong** — minor polish: surface active rest timer in top chrome if user tabs away during a workout |
| **Effort & Form Feel** | Optional RPE grid (`5–10` with RIR labels like `"2 reps left"`) and 1-tap `MuscleEngagementSelector` (`Yes, clearly` / `Moderately` / `Not really`) | No effort/RPE or muscle-feel capture (only exercise-level Require/Favorite/Dislike/Ban preferences) | **Nice-to-have (keep optional):** 1-tap optional feel/effort tag at exercise finish can feed beginner form confidence & progression |
| **Exercise Media & Cues** | Intentionally moved thumbnails behind an `[i]` modal (`docs/ui-discussion.md`: *"experienced users don't need thumbnails"*) | Front-and-center `AnatomicalVisualStage` with bundled 640×640 3D Blender loops, anatomy highlights, expandable 4-step form cues, and verified YouTube links | **Keep ours** — our 3D-first visual stage is vastly better for a returning beginner |

---

## 3. High-Value Ideas to Adopt Into Obsidian Fit (Prioritized)

### Priority 1 — Zero-Typing Set Logging (`ActiveWorkoutScreen.kt`)
Replace raw `BasicTextField`-only editing with a hybrid **zero-typing first, tap-to-type fallback** interaction:
- **Inline / Bottom-Sheet Weight Stepper:** Tapping a set's weight pill opens a compact obsidian stepper bar (or inline controls) with plate-aware increments: `-10 / -5 / -2.5 / +2.5 / +5 / +10` for `LB` (and `-5 / -2.5 / -1.25 / +1.25 / +2.5 / +5` for `KG`), long-press rapid repeat, **`BW`** display when weight is `0` on bodyweight movements, and a quick `"Copy to remaining sets"` action so Ali sets his working weight once for all 3 sets.
- **Target-Range Highlighted Rep Picker:** Tapping a set's reps pill opens a compact `1–20` tap grid (inspired by `ActionFooter.tsx` & `reps-grid.ts`) with the exercise's `repRange` (e.g., `10–12`) highlighted in electric cyan so Ali can log reps in one thumb tap without opening the keyboard.
- **Keep 1-Tap Check-Off:** Because we already pre-fill last session's weights and target reps, a set that matches plan stays a **single tap** on the check button — faster than `remyhonig/obsidian-fitness`'s 3-step post-set wizard.

### Priority 2 — Crash-Safe Active Session Autosave & Wall-Clock Rest Timer (`ObsidianFitViewModel.kt`, `Entities.kt`)
- **Wall-Clock Rest Timer:** Store `restEndElapsedRealtimeMs` (using `SystemClock.elapsedRealtime()`) instead of decrementing a counter inside `delay(1_000L)`. Recompute remaining seconds from the clock delta on every tick and lifecycle resume so locking the phone between sets never stalls or drifts the countdown. Add a subtle completion chime/vibration when rest hits `0:00`.
- **Active Session Draft Persistence:** Persist `status = "IN_PROGRESS"` rows in `workout_sessions` / `workout_set_logs` (or a debounced Room draft table, analogous to `AutosaveManager`) whenever a set is checked off or an exercise advances. If Android kills the process while Ali switches to Spotify or camera, reopening Obsidian Fit resumes right where he left off.
- **Bonus Telemetry:** Record `durationMinutes` (already derivable from `startedAtMillis` and `completedAtMillis`!) and optional `actualRestSeconds` for richer session summaries.

### Priority 3 — Simple Beginner Double-Progression Nudges & Exercise-Complete Feedback
Instead of a full ANTLR4 DSL, encode the exact beginner progression rule already documented in `docs/workout-catalog.md`:
- **Rule:** Parse the upper bound of `exercise.repRange` (e.g., `12` from `"10-12"`). If Ali completes all target sets at or above the top of the rep range with the same weight (and doesn't mark it "Too hard"), show a sleek **Obsidian-styled completion banner** right before advancing to the next exercise (and on the Workout Complete screen):
  - **Level Up (Emerald):** `"+5 lb next session · Hit 3×12 smoothly"` (or `+2.5 lb` for dumbbells/isolation; `+2.5 kg` / `+1 kg` in KG mode) — and automatically suggest that bumped weight next time!
  - **Hold / Solidify (Cyan):** `"Stay at 60 lb next session · Aim for 12 reps across all 3 sets"`
  - **PR Callout (Amber/Cyan badge):** Flag a new best weight or best single-set volume (`weight × reps`) per exercise by querying `workout_set_logs`.
- Keep the tone encouraging and obsidian-minimal (no broken-streak guilt popups).

### Priority 4 — Clickable Workout History Drill-Down & Consistency Calendar (`UpdatesHistoryScreen.kt` / `Daos.kt`)
- **Clickable Session Detail Sheet:** Tapping any `HistoryCard` opens a clean modal sheet showing session duration (`min`), Block 1 & Block 2 exercises in order, every logged set (`weight × reps`), per-exercise max weight, and total volume — using `workoutLogDao.getSetsForSession(sessionId)` which **already exists in `Daos.kt`!**
- **Monthly Consistency Calendar Strip:** Borrow the compact Mon–Sun calendar grid with electric-cyan workout dots from `HistoryScreen.tsx` (tap a date to filter, show monthly session count / weekly 3–4 day goal progress). Seeing dots fill in across 3–4 days/week is huge motivation for a returning beginner.

### Priority 5 — Optional 1-Tap "Muscle Feel / Effort" Cue (Post-Exercise, Never Blocking)
- Borrow a stripped-down version of `MuscleEngagementSelector` / RIR feel as an **optional** single-row pill strip on the exercise card (e.g., `Felt easy` / `Right on target` / `Felt heavy` or `Felt target muscle`).
- If Ali taps `Felt heavy` or `Didn't feel it`, we avoid recommending a weight jump next session and can even offer a 1-tap `Swap` or prompt him to review the 4 form cues / YouTube video.

---

## 4. What to Explicitly Skip (Stay Crisp & Focused)

| Feature in `remyhonig/obsidian-fitness` | Why We Should Skip It for Obsidian Fit |
| --- | --- |
| **ANTLR4 `fitness-dsl` & Markdown vault persistence** | Massive complexity for declarative powerlifting scripts; our Room DB + JSON catalog sync over GitHub is simpler, faster, and purpose-built for native Android. |
| **Mandatory 3-step post-set modal (`Reps → RPE → Weight`)** | Forces 3+ taps after every single set even when weight/reps didn't change; pre-filled rows with inline steppers + 1-tap check-off is faster on the gym floor. |
| **Gorilla mascot ("Brorilla") & Duolingo pastel feedback palette** | Heavy multi-MB mascot assets and bright pastel banners clash directly with Obsidian Fit's matte charcoal + electric cyan athletic visual identity. |
| **Hiding visuals behind an `[i]` modal button** | Designed for advanced lifters who already know every movement; Ali is returning as a beginner, and our 3D Blender mannequin loops + highlighted muscles are a core differentiator. |
| **Training Maxes (TM%), 5/3/1 calculators, & multi-session rule streaks / `💔` broken-streak toasts** | Over-engineered for beginner hypertrophy; broken-streak shaming hurts motivation when life gets in the way of a 3–4 day/week gym schedule. |
| **Supersets / interleaved rounds & set-duration / rep-tempo timers** | Directly conflicts with Obsidian Fit's strict non-mixing sequential 2-block workout model (`Block 1 → Block 2`) and adds noisy timer chrome. |
| **Gym visual 180×180 GIFs/JPGs from `exercises-dataset`** | Copyrighted (excluded from MIT license), low resolution, and visually inconsistent with our custom 3D Blender renders. |
| **Dutch YAML AI-coach copy/paste feedback prompts** | Unnecessary workaround — Ali already updates his catalog and gets coaching directly in chat with live GitHub sync. |

---

## 5. Recommended Next Implementation Sequence

If Ali wants to turn these findings into a crisp `v1.1.0` Android release without bloating the app:

1. **Quick Reliability & History Win (Low Risk, High Polish):**
   - Switch `ObsidianFitViewModel` rest timer to wall-clock `SystemClock.elapsedRealtime()` + haptic/audio completion cue.
   - Persist active workout drafts in Room so mid-workout app kills never lose logged sets.
   - Wire `workoutLogDao.getSetsForSession(sessionId)` into a clickable **Session Detail** bottom sheet + compact **Monthly Calendar** above Recent Workouts.
2. **Gym-Floor Ergonomics Win (Biggest Daily UX Upgrade):**
   - Add zero-typing weight steppers (plate-aware `LB`/`KG` increments, `BW` for `0`, `"Apply to remaining sets"`) and a target-range highlighted `1–20` rep tap picker to `ActiveWorkoutScreen.kt`.
3. **Beginner Progression & Smart Swap Win:**
   - Add automatic double-progression next-session weight nudges + exercise PR badges computed from `workout_set_logs`.
   - Enrich our 84-exercise `workout-catalog.json` (and future chat-added exercises) with normalized `targetMuscle` tags + search aliases derived from MIT-licensed `exercises-dataset` (and `mechanic` from `free-exercise-db`) to power smarter search and same-target equipment swaps.
