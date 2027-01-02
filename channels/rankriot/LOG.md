# RankRiot log

Built by the timer from the JSON files. Don't edit it by hand.

## Totals

| Measure | Number |
|---|---|
| Posted | 28 |
| Views so far | 25743 |
| Subscribers | 22 |
| Waiting to post | 60 |
| In reserve | 12 |
| Videos reviewed | 160 |
| Approved | 139 |
| Approved without edits | 0 |
| Rejected | 21 |
| Rejected after passing every check | 5 of 76 (counted from 2026-12-26) |
| Work per posted video | 10 minutes (269 minutes, 27 videos) |
| Median render time | 54s |

## Experiments

| Test | Question | Goal it serves | Status | Learned | App change |
|---|---|---|---|---|---|
| [e001](experiments/e001.md) | Do joke rankings or animal monologues keep people watching? | 5. Learn from results | 24 of 24 posted, waiting for YouTube's stats |  |  |
| [e002](experiments/e002.md) | Do story titles or list titles keep people watching? | 1. Make good videos alone | Ready, waits for e004 |  |  |
| [e003](experiments/e003.md) | Do endings that loop into the first line keep people watching longer than endings that stop? | 6. Grow a channel | Ready, waits for e004 |  |  |
| [e004](experiments/e004.md) | Which kind of video holds people best? | 5. Learn from results | 4 of 40 posted |  |  |

## What to test next

Score = how much it could help x its chance / the days it adds. The numbers are guesses, made before the test.

| Score | Question | Goal | Could help (1-5) | Chance | Days | Why | Status |
|---|---|---|---|---|---|---|---|
| 120 | Do endings that loop into the first line keep people watching longer than endings that stop? | 6 | 3 | 40% | 1 | Shorts repeat by themselves, so a line that runs into the start could win a second watch. It shares test 2's videos, so it adds about a day of work | [e003](experiments/e003.md) |
| 33 | Does opening on the funniest line, before any title or count, stop more people swiping away? | 6 | 5 | 40% | 6 | The first finished video lost 60% of people at the start, and only 43% of the rest reached the end. One video so far, so score it again when there are 12 | waiting |
| 30 | Which kind of video holds people best? | 5 | 5 | 60% | 10 | Both formats so far are deadpan animal jokes. A better kind of video could multiply views; titles and endings only add to one, so this goes before them | [e004](experiments/e004.md) |
| 28 | Does a better joke writer beat the old one with no edits by a person? | 1 | 5 | 45% | 8 | The biggest gap: no video has been good enough without edits. The writer has to get better first, so 2 days of work and 6 of posts | waiting |
| 23 | Do animals that did well once do well again? | 2 | 4 | 35% | 6 | If they do, the app can choose its own subjects from its results | waiting |
| 20 | Are 11-second videos watched better than 17-second ones? | 6 | 3 | 40% | 6 | Two animals instead of three. Shorter ones are easier to finish, but have fewer jokes | waiting |
| 15 | Does the animal's real sound in the first second make people stay? | 6 | 3 | 35% | 7 | Sound is part of the first impression. It needs licensed sounds, so a day more | waiting |
| 12 | Does a different dry voice keep people better? | 6 | 3 | 25% | 6 | One voice reads everything. The owner likes this one | waiting |
| 10 | Do rankings people can argue with get more comments? | 6 | 2 | 30% | 6 | 0 comments so far. Comments may help reach, but that is not proven | waiting |
| 6 | Do 2 posts a day reach as many people as 4? | 8 | 3 | 25% | 12 | Fewer, better videos would look less mass-produced. It needs a week of each | waiting |

## Are the tests big enough?

Stayed: videos on the same side vary by 22% of their average, so 12 a side would notice a real 20% gain 65% of the time and a 10% gain 26%.

Watched: videos on the same side vary by 19% of their average, so 12 a side would notice a real 20% gain 78% of the time and a 10% gain 31%.

## What viewers said

| Likes | Comment | Video |
|---|---|---|
| 0 | Parots don’t just repeat they learn, if you teach a parrot colors it will be able to identify those colors on things you didn’t teach it | [I Only Repeat What I Hear](https://youtube.com/shorts/ToHqWf4ZzfY) |

## What the app got wrong

Every edited or rejected video, by its main fault.

| Fault | Videos |
|---|---|
| not recorded | 84 |
| other | 30 |
| joke | 25 |
| ending | 12 |
| clip | 9 |

## Work sessions

| When (UTC) | Minutes | Done |
|---|---|---|
| 2027-01-01 19:41 | 18 | Posting healthy: 27 up, format test 3 of 40. Rebuilt the picture check, which now catches 5 of 9 known bad clips instead of 1. |
| 2027-01-01 08:09 | 17 | Made the last 5 format-test videos, so all 40 are ready. Added a check for empty pictures and tried it on all 348 queued clips: no false alarms. Corrected two facts before queueing. |
| 2026-12-30 19:44 | 22 | Made and queued 10 format-test videos, two of each kind (35 of 40 now). Read the first finished video: 40% stayed past the start, 43% of those reached the end. Scored a test idea about the opening. Checked facts by hand and corrected two that were too strong. |
| 2026-12-29 19:40 | 20 | Made and queued 10 format-test videos, two of each kind (25 of 40 now). Fixed a crash and false warnings in the picture check. The fact checker caught a wrong size for the smallest bone. |
| 2026-12-29 08:31 | 25 | Independent review of the data system, then fixed it: finished stats only, Pacific days, every video read, all numbers kept |
| 2026-12-28 19:48 | 26 | Made 10 videos for the format round (15 of 40 now), fixed how quiz facts are checked, pointed 4 covers at a clearer animal |
| 2026-12-28 11:21 | 30 | Put kinds of video before details: built three new kinds and rounds, let checked countdowns into the queue, and queued the first 5 of 40 videos |
| 2026-12-28 08:12 | 25 | Scored 8 ideas, paired test 3 with test 2, made 12 looping endings |
| 2026-12-27 19:40 | 19 | Filled test 2, made the joke judge better (51% to 61%), sent the weekly report |
| 2026-12-27 07:02 | 30 | Doubled tests to 12 a side, filled test 1, tied tests to goals, added app-against-app tests, built comment reading |
| 2026-12-27 06:49 | 12 | Audited the setup: added a failure alarm, proved the stats on YouTube, recorded subscribers, blocked night posts, listed 5 open risks |
| 2026-12-26 20:48 | 12 | Built the live dashboard |
| 2026-12-26 20:35 | 13 | Queued test 2 (12 videos, 8 minutes), then built the experiment pages, predictions and view history |

## App changes and why

| Date | Experiment | Change | Evidence |
|---|---|---|---|
| 2027-01-01 |  | The picture check looks at the start, middle and end of every shot for the animal's face, and looks twice before doubting one | Clips where the animal was cut off or walked away got 7 videos rejected by hand. On 43 real clips, 9 of them bad, the old check caught 1 and the new one 5, with 1 false alarm in 34 good ones. Same clips used to design it, so expect a little worse |
| 2027-01-01 |  | Short faults at Google are waited out, and the alarm email needs two failed runs in a row | 1 of the last 24 hours' runs failed on a Google error (HTTP 500) that was gone by the next run, and it sent the owner several emails about nothing they could fix |
| 2027-01-01 | e004 | Videos with an empty picture, such as a plain wall with nothing in it, now fail the render check | 1 of today's 5 new videos showed a blank yellow screen for about 2 seconds, and only a person looking caught it. The check flags that clip and none of 60 good ones |
| 2027-01-01 | e004 | Known fault, not fixed yet: the fact check can call a claim wrong while quoting proof of it | 1 of 9 claims in the last two fact videos: 'a cow has one stomach', against a quote saying the same. A person had to vouch. Worth fixing only if quizzes or countdowns win the round |
| 2026-12-30 |  | Covers get no more time for now | YouTube's first cover files: covers were shown 339 times in 4 days, while the same videos have about 12,000 views so far, nearly all from the Shorts feed, where no cover shows |
| 2026-12-30 | e004 | The picture check knows a hermit crab is a crab | 1 of 2 joke rankings today was refused for it; made again, it passes with 0 warnings |
| 2026-12-29 | e004 | The picture check works on hand-written scripts that name their clips, and knows 'The Pelican' is a pelican | Both joke rankings written this way failed: first a crash, then 6 false clip warnings that blocked approval. After the fix, 0 warnings on the same 2 videos |
| 2026-12-29 |  | Stats wait until YouTube has finished counting, use its Pacific days, and every number it gives is kept in numbers | An independent review found that half-finished stats could be saved for good, one of 12 videos would have lost its first evening, only the newest 50 videos were watched, and hourly likes and comments were thrown away. Changed before any stats were read |
| 2026-12-28 | e004 | The fact checker now splits a quiz question into real claims, joining the question to its right answer | It asked the model to label claims 'hook or rank', which a quiz doesn't have, so they were thrown away: 0 of 3 proven before, 7 of 7 after on the food quiz. It also caught a false one: no edible honey was found in Egyptian tombs |
| 2026-12-28 | e004 | Added three kinds of video (mock documentary, timed quiz, captions with no voice), let fact-checked countdowns into the queue, and added rounds that compare several kinds at once | The first test compares two alike formats and the next two were about details. The owner asked why formats weren't tested first. That was a fair catch: no idea on the list was a new kind of video |
| 2026-12-28 | e003 | Ideas are scored, and two tests can share the same videos | Asked if the choice of tests was optimal: 0 of 2 had been compared with other ideas, and tests ran one at a time. Test 3 adds no posts: 12 of test 2's 24 videos got a looping ending |
| 2026-12-27 |  | The joke judge sees rejected lines and grades twice | On 119 fresh jokes marked blind it put the better one first 61% of the time, 51% before; 50% is guessing. Its final three picks were no better than chance yet, so jokes still need a person |
| 2026-12-27 | e002 | Test 2 has all 24 videos | 6 more a side, 3 of them re-rendered because an animal was hard to see. Both tests now hold 41 unposted videos, about 10 days at 4 a day; the reserve is 12 of 28 |
| 2026-12-27 | e001 | Test 1 has all 24 videos | 6 new rankings and 6 monologues moved from the reserve, which is down to 12 of 28. Test 2 still needs 12 more |
| 2026-12-27 |  | The app can be tested old version against new | The owner's idea. No hand edits on either side, so viewers judge the writer itself; today 0 of 68 approved videos had none |
| 2026-12-27 |  | Viewers' comments are read on every run, and every experiment names the goal it serves | Nobody read comments before, and 0 of 2 experiments were tied to a goal |
| 2026-12-27 |  | Tests are 12 videos a side, not 6 | Simulated at a guessed medium spread: a real 20% gain is found 82% of the time, not 58%. Changed before any result was in |
| 2026-12-27 |  | Failures open an issue, stats are proven early, subscribers are recorded | Audit after 4 posts: the clock's runs belong to a bot, so a failure emailed nobody; the numbers that decide experiments had never been read from YouTube; the goal needs subscriber growth but 0 readings were kept |
| 2026-12-26 |  | A live dashboard shows what's going on | Seeing the channel's state meant opening several files. The page reads one small file the timer writes on every run |
| 2026-12-26 |  | Every experiment gets a page with a prediction and a decision; views are kept over time | Before this, 0 of 2 experiments had a prediction, each run overwrote the last view count, and 22 of 84 reviews only said 'lines written by hand' |
| 2026-12-26 | e001 | The first video has the old voice spacing | It posted before the 25 December fix, so it has a 0.21s pause mid-sentence that the other 11 don't. Posts now record the app version |
| 2026-12-26 | e001 | Early views, from before the app kept every reading | Animals You Don't Want On Your Flight: 278 at 2.1h, 749 at 20.5h. The Goose Who Bought A Lake: 126 at 2.5h, 151 at 3.0h. Read from the saved versions of log.json |
| 2026-12-26 | e002 | Test 2 queued: story titles or list titles | 10 rankings came from the reserve with new titles, 2 are new from lines the app wrote. The reserve is down to 18 of 28 and needs refilling |
| 2026-12-26 |  | A clock that restarts itself starts the posts | GitHub's schedule started nothing between 03:03 and 18:25 UTC, with 14:17 and two hourly tries due |
| 2026-12-26 |  | The timer tries every hour, not 4 times a day | GitHub started runs 2 to 5 hours late, so a day after launch only 1 video was up. Still 4 posts a day at most, 2h45m apart |
| 2026-12-26 |  | Posts can be 1 hour apart, not 2 | GitHub ran the timer late, and two runs landed 1h59m apart, which would have wasted a slot |
| 2026-12-25 |  | 0.2s more silence between jokes | The gap between jokes (0.64s) was shorter than the voice's pause inside one (0.75-0.82s), so jokes ran together. Now 0.83s |
| 2026-12-25 |  | Animal and verb are said as one sentence | The owner heard odd spacing. 'The goose, boarded' paused 0.21s mid-sentence in most rankings; now 0.01s. The first video had already posted with the old spacing |
| 2026-12-25 |  | Tried and dropped: four endings for every setup | Twice the drafts (96, not 48) but a blind marking of the picks tied, 6 points each |
| 2026-12-25 |  | The joke judge also sees approved jokes | It still barely works: it put a good line above a bad one 56% of the time, 43% before, 50% is a coin flip. Next to fix |
| 2026-12-25 |  | The joke writer sees all 48 approved jokes, not 8 | 18 of 55 lines usable, against about 7 of 48 before (marked by Claude, not blind). A bigger model with the same examples wrote 0 of 60 |
| 2026-12-25 |  | Every video gets a cover | All 40 looked at: 30 needed the picture moved up so the words don't hide the animal. Not yet tried on YouTube |
| 2026-12-25 |  | No more than 3 titles may start with the same two words | 16 of 40 queued titles began 'Animals Ranked' |
| 2026-12-25 |  | Hits get follow-ups, up to one post in four | A hit is 3x the usual first-day views, at least 100, with 5 others to compare to. Not yet used: nothing is posted |
| 2026-12-25 |  | Videos open on the first clip's liveliest moment | In the stillest 8 of 40 openings the picture hardly changed (0.5-1.3, median 2.8) |
| 2026-12-25 |  | Rankings have 3 animals, not 5 | A median of 36s became 17s. Monologues are 19s, so experiment e001 is much less about length |
| 2026-12-25 |  | Rankings start on the joke | The first joke started 4.8s in, after the spoken title and 'Number five'. Now only the name is said and it starts at 0.8s (medians of 6) |
| 2026-12-25 |  | The new joke writer ran end to end for the first time | 1 script, 32 jokes from 8 animals: best scored 6 of 10, and 3 of the 5 chosen were usable as written. Still needs edits by hand |
| 2026-12-25 |  | New joke writer: trait plus duty, four jokes per animal, scored by a second model | Only 1 in 3 scripts was usable before. Not yet run end to end: daily model limit reached. The small model can't judge: its order agreed -0.19 with the main one's on 16 jokes |
| 2026-12-25 |  | Videos render in 58s instead of 87s | Same script timed twice. Voice lines recorded 3 at a time (13s to 2s); encoder on veryfast at crf 17, SSIM 0.9692 against 0.9690 before |
| 2026-12-24 |  | The vision check looks at the moment shown, not the start of the clip | It called an owl a 'flicker' 6 times out of 6: every look was at the same empty hole |
| 2026-12-24 |  | The sound check ignores numbers | A clean video scored 89% because 'forty dollars' was heard as $40 |
| 2026-12-24 |  | Qwen stays the joke writer | Tried gpt-oss-120b with the new examples: its 1 finished script was worse |
| 2026-12-24 |  | The writer is shown approved lines as examples, different ones each time | It had 3 fixed examples and copied them. First tries: 1 of 3 new scripts was usable, so jokes are still the weakest part |
| 2026-12-24 |  | GitHub rehearses the next video whenever the plan changes, without posting | Posting depends on the voice service working from GitHub, which had never been tried |
| 2026-12-24 |  | Clip details are remembered on disk | 9 of 21 renders failed on Pexels' hourly limit; one video looked up the same clip up to 6 times |
| 2026-12-24 |  | A new video may share at most 2 clips with earlier ones | Repeats look mass-produced; the first batch reused 10 clips |
| 2026-12-24 |  | Example jokes in the prompt can't come back as jokes | The boss ranking's #2 joke was one of the examples, word for word |
| 2026-12-24 |  | A model looks at a frame of every clip and flags wrong, tiny or crowded animals | 3 of 6 joke rankings seen had a bad clip: a sloth bear as the sloth, a cow too far away, an owl with no head |
| 2026-12-24 |  | A monologue stays with one animal: clips filmed together by one person, or later moments of one long clip | 6 of 6 monologues rejected because 2-5 different animals played one character |
| 2026-12-24 |  | Pexels searches ask for 80 clips, not 20 | 20 hid most footage: same-animal sets went from about 12 animals to 21 of the 24 tried |
| 2026-12-24 |  | The last line can't mention an animal that isn't in the video | 1 of 1 new joke ranking ended on a capybara that had been cut |
| 2026-12-24 |  | Monologues only use clips of a single animal | 1 of 1 monologue rejected for showing flocks. Only 12 of 20 animals tested have 5+ solo clips |
| 2026-12-24 |  | Sound check: every video is transcribed and compared with its script | Nothing listened to the audio before. 10 finished videos scored 97-100%, so the pass mark is 90% |

## Reviews

| Date | Video | Format | Length | Verdict | Edited | Fault | Notes |
|---|---|---|---|---|---|---|---|
| 2027-01-01 | 3-facts-that-sound-like-lies | ranking | 21s | approved | yes | clip | Two clips swapped: one was nearly black, one showed a blank yellow screen for 2 seconds (now a check). Facts corrected: flamingos hatch greyish-red, not gray; the 1830s pills were tomato, not ketchup. Vouched: NWS on lightning's heat, Popular Science on ketchup as a stomach cure |
| 2027-01-01 | the-human-building-furniture | documentary | 21s | approved | yes | other | The last line said complete over a pile of parts; rewritten to match. No faces in any clip |
| 2027-01-01 | 3-trick-questions-about-animals | quiz | 25s | approved | yes | other | The fact check called 'a cow has one stomach' wrong while quoting 'one large stomach with four compartments'. Vouched: that quote, and IFAW on the ostrich's eye being bigger than its brain |
| 2027-01-01 | every-friend-group-has-these | captions | 13s | approved | yes | other | Written by hand: the app has no writer for this kind yet |
| 2027-01-01 | if-your-therapist-was-an-animal | joke_ranking | 17s | approved | yes | joke | Written by hand to fill the format test; the app's own writer was not asked |
| 2026-12-30 | 3-landmarks-with-a-secret | ranking | 24s | approved | yes | other | First version said the Eiffel Tower grows six inches; its own site says a few millimetres, so rewritten. Vouched: toureiffel.paris on the summer growth, the National Park Service on the statue's first color. The opening line is about Big Ben, which is proven |
| 2026-12-30 | 3-cat-and-dog-questions | quiz | 27s | approved | yes | clip | The dog's nose was out of frame when the answer was 'nose'; swapped. 'No two are the same' softened to what the study shows. Vouched: Choi et al. 2021, Animals, on dog nose patterns |
| 2026-12-30 | 3-animals-that-sound-made-up | ranking | 22s | approved | yes | clip | Hummingbird clips never showed the bird, only the feeder; swapped. Vouched for flying backwards: Audubon says so |
| 2026-12-30 | everyone-in-the-group-chat | captions | 15s | approved | yes | other | Written by hand: the app has no writer for this kind yet |
| 2026-12-30 | the-family-road-trip | captions | 14s | approved | yes | other | Written by hand: the app has no writer for this kind yet |
| 2026-12-30 | 3-space-questions-no-guessing | quiz | 27s | approved | yes | other | Written by hand: the app has no writer for this kind yet. Vouched for 'you're seeing the past': it follows from the proven eight minutes the light takes |
| 2026-12-30 | the-camper-on-day-one | documentary | 21s | approved | yes | other | Written by hand: the app has no writer for this kind yet. No faces in any clip |
| 2026-12-30 | worst-realtors-ranked | joke_ranking | 17s | approved | yes | clip | The picture check refused a hermit crab because it saw a crab; the check now knows they match |
| 2026-12-30 | the-commuter-at-rush-hour | documentary | 21s | approved | yes | other | Written by hand: the app has no writer for this kind yet. No faces in any clip |
| 2026-12-30 | worst-roommates-ranked | joke_ranking | 16s | approved | yes | joke | Written by hand to fill the format test; the app's own writer was not asked |
| 2026-12-29 | 3-color-questions-that-sound-fake | quiz | 27s | approved | yes | other | Polar bear clip had the bear behind the answers, swapped. Vouched: NASA on blue Mars sunsets and dust; Wikipedia's Carrot on 10th century purple roots and 11th to 12th century yellow ones |
| 2026-12-29 | 3-body-questions-you-should-know | quiz | 25s | approved | yes | other | Fact check caught 'the size of a grain of rice' for a 3 mm bone; line rewritten. Vouched for skin as the largest organ: Cleveland Clinic and National Geographic both say so |
| 2026-12-29 | if-your-waiter-was-an-animal | joke_ranking | 17s | approved | yes | other | First parrot clip cut its head out of frame, swapped for one that shows it |
| 2026-12-29 | animals-at-your-job-interview | joke_ranking | 17s | approved | yes | joke | Written by hand to fill the format test; the app's own writer was not asked |
| 2026-12-29 | first-day-back-at-work | captions | 12s | approved | yes | other | Written by hand: the app has no writer for this kind yet |
| 2026-12-29 | my-group-project | captions | 15s | approved | yes | other | Written by hand: the app has no writer for this kind yet |
| 2026-12-29 | the-shopper-on-a-sunday | documentary | 21s | approved | yes | other | Said the cart was full when the clip shows two snacks in it; line rewritten to match |
| 2026-12-29 | the-traveler-at-the-airport | documentary | 23s | approved | yes | other | Written by hand: the app has no writer for this kind yet. No faces in any clip |
| 2026-12-29 | 3-things-invented-by-accident | ranking | 24s | approved | yes | other | Written by hand: the app has no writer for this kind yet. All 5 facts proven |
| 2026-12-29 | 3-animal-bodies-that-make-no-sense | ranking | 24s | approved | yes | other | Written by hand: the app has no writer for this kind yet. Vouched for the giraffe's seven neck bones: Wikipedia's Giraffe article says its neck has seven vertebrae like most mammals |
| 2026-12-28 | 3-foods-with-a-strange-past | ranking | 26s | approved | yes | other | written by hand to start the round on time. Vouched: the 1511 Mecca coffee ban under Khair Beg is in standard coffee histories; Wikipedia's Cocoa bean article has beans as currency in Mesoamerica before the Spanish |
| 2026-12-28 | 3-geography-questions-all-traps | quiz | 27s | approved | yes | other | written by hand: the app can make this format but not write it yet. Vouched: Wikipedia's Nubian pyramids article counts about 255, more than double Egypt's; Antarctica is the largest desert by area at about 14 million square km |
| 2026-12-28 | 3-strangest-ways-animals-sleep | ranking | 24s | approved | yes | other | written by hand to start the round on time. Vouched: sea otters resting on their backs wrapped in kelp is well documented, the checker's article only covers pups; the hook is an opinion |
| 2026-12-28 | 3-food-questions-that-feel-wrong | quiz | 27s | approved | yes | other | written by hand: the app can make this format but not write it yet |
| 2026-12-28 | the-group-trip-one-hour-in | captions | 13s | approved | yes | other | written by hand: the app can make this format but not write it yet |
| 2026-12-28 | every-monday-meeting | captions | 14s | approved | yes | other | written by hand: the app can make this format but not write it yet |
| 2026-12-28 | the-gym-in-early-january | documentary | 26s | approved | yes | other | written by hand: the app can make this format but not write it yet |
| 2026-12-28 | worst-substitute-teachers-ranked | joke_ranking | 14s | approved | yes | joke | the app's writer wasn't used: its drafts still need most jokes replaced, and the round needed these in time |
| 2026-12-28 | animals-running-airport-security | joke_ranking | 16s | approved | yes | joke | the app's writer wasn't used: its drafts still need most jokes replaced, and the round needed these in time |
| 2026-12-28 | my-wedding-dj-was-a-rooster | joke_ranking | 16s | approved | yes | joke | the app's writer wasn't used: its drafts still need most jokes replaced, and the round needed these in time |
| 2026-12-28 | 3-animals-deadlier-than-sharks | ranking | 29s | approved | yes | other | written by hand: the app's own rewrite was dull and off the subject. Wikipedia says 4.3 shark deaths a year, a handful; about 500 for hippos is the usual estimate; the years follow from the two figures |
| 2026-12-28 | 3-animal-questions-each-harder | quiz | 26s | approved | yes | other | written by hand: the app can make this format but not write it yet. Wombats do make cube-shaped droppings; a published study explains it, the checker just found no quote |
| 2026-12-28 | everyone-at-the-family-reunion | captions | 14s | approved | yes | other | written by hand: the app can make this format but not write it yet |
| 2026-12-28 | the-office-worker-in-the-wild | documentary | 25s | approved | yes | other | written by hand: the app can make this format but not write it yet |
| 2026-12-28 | the-male-discovers-a-barbecue | documentary | 23s | approved | yes | other | written by hand: the app can make this format but not write it yet |
| 2026-12-28 | i-shared-a-hotel-room-with-an-owl | joke_ranking | 15s | approved | yes | ending | looping ending written by hand, the app cannot write one yet |
| 2026-12-28 | i-did-karaoke-with-a-rooster | joke_ranking | 18s | approved | yes | ending | looping ending written by hand, the app cannot write one yet |
| 2026-12-28 | worst-librarians-ranked | joke_ranking | 16s | approved | yes | ending | looping ending written by hand, the app cannot write one yet |
| 2026-12-28 | worst-museum-guards-ranked | joke_ranking | 17s | approved | yes | ending | looping ending written by hand, the app cannot write one yet |
| 2026-12-28 | i-told-a-parrot-my-secret | joke_ranking | 16s | approved | yes | ending | looping ending written by hand, the app cannot write one yet |
| 2026-12-28 | my-plumber-is-a-duck | joke_ranking | 18s | approved | yes | ending | looping ending written by hand, the app cannot write one yet |
| 2026-12-28 | worst-detectives-ranked | joke_ranking | 17s | approved | yes | ending | looping ending written by hand, the app cannot write one yet |
| 2026-12-28 | worst-barbers-ranked | joke_ranking | 16s | approved | yes | ending | looping ending written by hand, the app cannot write one yet |
| 2026-12-28 | i-let-a-seagull-take-my-order | joke_ranking | 18s | approved | yes | ending | looping ending written by hand, the app cannot write one yet |
| 2026-12-28 | i-let-a-goat-be-my-doctor | joke_ranking | 17s | approved | yes | ending | looping ending written by hand, the app cannot write one yet |
| 2026-12-28 | worst-tour-guides-ranked | joke_ranking | 16s | approved | yes | ending | looping ending written by hand, the app cannot write one yet |
| 2026-12-28 | worst-gym-partners-ranked | joke_ranking | 16s | approved | yes | ending | looping ending written by hand, the app cannot write one yet |
| 2026-12-27 | worst-flight-attendants-ranked | joke_ranking | 18s | approved | yes | joke | premise and jokes written by hand, the writer is too weak |
| 2026-12-27 | i-shared-a-hotel-room-with-an-owl | joke_ranking | 16s | approved | yes | joke | premise and jokes written by hand, the writer is too weak |
| 2026-12-27 | worst-car-salesmen-ranked | joke_ranking | 18s | approved | yes | joke | premise and jokes written by hand, the writer is too weak |
| 2026-12-27 | i-did-karaoke-with-a-rooster | joke_ranking | 18s | approved | yes | joke | premise and jokes written by hand, the writer is too weak |
| 2026-12-27 | worst-librarians-ranked | joke_ranking | 16s | approved | yes | joke | premise and jokes written by hand, the writer is too weak |
| 2026-12-27 | i-let-a-cat-house-sit | joke_ranking | 18s | approved | yes | joke | premise and jokes written by hand, the writer is too weak |
| 2026-12-27 | worst-museum-guards-ranked | joke_ranking | 17s | approved | yes | joke | premise and jokes written by hand, the writer is too weak |
| 2026-12-27 | my-taxi-driver-was-a-tortoise | joke_ranking | 17s | approved | yes | joke | premise and jokes written by hand, the writer is too weak |
| 2026-12-27 | worst-weather-reporters-ranked | joke_ranking | 18s | approved | yes | joke | premise and jokes written by hand, the writer is too weak |
| 2026-12-27 | i-told-a-parrot-my-secret | joke_ranking | 16s | approved | yes | joke | premise and jokes written by hand, the writer is too weak |
| 2026-12-27 | worst-chefs-ranked | joke_ranking | 17s | approved | yes | joke | premise and jokes written by hand, the writer is too weak |
| 2026-12-27 | my-plumber-is-a-duck | joke_ranking | 18s | approved | yes | joke | premise and jokes written by hand, the writer is too weak |
| 2026-12-27 | i-shared-a-hotel-room-with-an-owl | joke_ranking | 16s | rejected | no | clip | the owl can hardly be seen in the tree |
| 2026-12-27 | worst-flight-attendants-ranked | joke_ranking | 18s | rejected | no | clip | the ostrich's head can't be seen |
| 2026-12-27 | worst-museum-guards-ranked | joke_ranking | 17s | rejected | no | clip | the parrot and the pigeon drift out of the picture |
| 2026-12-27 | i-hired-a-duck-as-my-plumber | joke_ranking | 18s | approved | yes | joke | premise and jokes written by hand, the writer is too weak |
| 2026-12-27 | worst-lifeguards-ranked | joke_ranking | 16s | approved | yes | joke | premise and all three jokes written by hand |
| 2026-12-27 | worst-surgeons-ranked | joke_ranking | 17s | approved | yes | joke | picked other drafts, replaced the sleeping surgeon joke |
| 2026-12-27 | worst-judges-ranked | joke_ranking | 18s | approved | yes | joke | picked other drafts, tightened two weak endings |
| 2026-12-27 | worst-delivery-drivers-ranked | joke_ranking | 16s | approved | yes | joke | picked other drafts, sharpened the cat line |
| 2026-12-27 | i-hired-a-husky-as-my-trainer | joke_ranking | 17s | approved | yes | joke | picked other drafts, wrote the ostrich joke |
| 2026-12-27 | worst-parking-jobs-ranked | joke_ranking | 17s | approved | yes | joke | picked other drafts, wrote the owl joke |
| 2026-12-27 | worst-lifeguards-ranked | joke_ranking | 16s | rejected | no | clip | the husky walks out of the picture |
| 2026-12-27 | worst-delivery-drivers-ranked | joke_ranking | 16s | rejected | no | clip | the owl's head is out of view |
| 2026-12-26 | worst-detectives-ranked | joke_ranking | 17s | approved | yes |  | retitled from the reserve; frames looked at |
| 2026-12-26 | i-went-on-a-date-with-a-penguin | joke_ranking | 16s | approved | yes |  | retitled from the reserve; frames looked at |
| 2026-12-26 | worst-barbers-ranked | joke_ranking | 16s | approved | yes |  | app-written lines, edited; frames looked at |
| 2026-12-26 | i-took-life-advice-from-a-camel | joke_ranking | 18s | approved | yes |  | retitled from the reserve; frames looked at |
| 2026-12-26 | worst-neighbors-ranked | joke_ranking | 17s | approved | yes |  | retitled from the reserve; frames looked at |
| 2026-12-26 | i-let-a-seagull-take-my-order | joke_ranking | 18s | approved | yes |  | retitled from the reserve; frames looked at |
| 2026-12-26 | worst-coworkers-ranked | joke_ranking | 17s | approved | yes |  | retitled from the reserve; frames looked at |
| 2026-12-26 | i-let-a-goat-be-my-doctor | joke_ranking | 17s | approved | yes |  | retitled from the reserve; frames looked at |
| 2026-12-26 | worst-tour-guides-ranked | joke_ranking | 16s | approved | yes |  | retitled from the reserve; frames looked at |
| 2026-12-26 | my-pilot-was-a-meerkat | joke_ranking | 19s | approved | yes |  | app-written lines, edited; frames looked at |
| 2026-12-26 | worst-gym-partners-ranked | joke_ranking | 15s | approved | yes |  | retitled from the reserve; frames looked at |
| 2026-12-26 | i-hired-a-hippo-to-babysit | joke_ranking | 16s | approved | yes |  | retitled from the reserve; frames looked at |
| 2026-12-25 | life-advice-from-a-hamster | joke_ranking | 20s | approved | yes |  | best 3 of 5 hand-written jokes; frames looked at, animals are right |
| 2026-12-25 | new-neighbors-moved-in-they-re-animals | joke_ranking | 19s | approved | yes |  | best 3 of 5 hand-written jokes; frames looked at, animals are right |
| 2026-12-25 | never-let-a-seagull-take-your-order | joke_ranking | 20s | approved | yes |  | best 3 of 5 hand-written jokes; frames looked at, animals are right |
| 2026-12-25 | the-worst-tour-guides-on-earth | joke_ranking | 18s | approved | yes |  | best 3 of 5 hand-written jokes; frames looked at, animals are right |
| 2026-12-25 | do-not-see-this-doctor | joke_ranking | 19s | approved | yes |  | best 3 of 5 hand-written jokes; frames looked at, animals are right |
| 2026-12-25 | my-coworkers-are-all-animals | joke_ranking | 19s | approved | yes |  | best 3 of 5 hand-written jokes; frames looked at, animals are right |
| 2026-12-25 | blind-dates-but-they-re-animals | joke_ranking | 18s | approved | yes |  | best 3 of 5 hand-written jokes; frames looked at, animals are right |
| 2026-12-25 | the-worst-detectives-in-nature | joke_ranking | 19s | approved | yes |  | best 3 of 5 hand-written jokes; frames looked at, animals are right |
| 2026-12-25 | gym-partners-i-regret | joke_ranking | 17s | approved | yes |  | best 3 of 5 hand-written jokes; frames looked at, animals are right |
| 2026-12-25 | who-let-the-hippo-babysit | joke_ranking | 18s | approved | yes |  | best 3 of 5 hand-written jokes; frames looked at, animals are right |
| 2026-12-25 | if-your-boss-was-an-animal | joke_ranking | 17s | approved | yes |  | best 3 of 5 hand-written jokes; frames looked at, animals are right |
| 2026-12-25 | living-with-animals-ranked | joke_ranking | 19s | approved | yes |  | best 3 of 5 hand-written jokes; frames looked at, animals are right |
| 2026-12-25 | living-with-animals-ranked | joke_ranking | 19s | rejected | yes |  | the sloth is hidden by leaves |
| 2026-12-25 | i-hired-a-goat-as-my-lawyer | joke_ranking | 18s | approved | yes |  | best 3 of 5 hand-written jokes; frames looked at, animals are right |
| 2026-12-25 | never-invite-these-animals-to-a-wedding | joke_ranking | 19s | approved | yes |  | best 3 of 5 hand-written jokes; frames looked at, animals are right |
| 2026-12-25 | worst-getaway-drivers-ranked | joke_ranking | 18s | approved | yes |  | best 3 of 5 hand-written jokes; frames looked at, animals are right |
| 2026-12-25 | animals-you-don-t-want-on-your-flight | joke_ranking | 19s | approved | yes |  | best 3 of 5 hand-written jokes; frames looked at, animals are right |
| 2026-12-25 | everyone-says-i-look-peaceful | monologue | 19s | approved | yes |  | lines written by hand; frames looked at by hand, no vision model |
| 2026-12-25 | my-neighbors-can-see-everything | monologue | 25s | approved | yes |  | lines written by hand; frames looked at by hand, no vision model |
| 2026-12-25 | i-m-five-minutes-away | monologue | 22s | approved | yes |  | lines written by hand; frames looked at by hand, no vision model |
| 2026-12-25 | the-other-panda | monologue | 22s | approved | yes |  | lines written by hand; frames looked at by hand, no vision model |
| 2026-12-25 | i-left-for-work-on-tuesday | monologue | 23s | approved | yes |  | lines written by hand; frames looked at by hand, no vision model |
| 2026-12-25 | i-only-asked-for-a-trim | monologue | 21s | approved | yes |  | lines written by hand; frames looked at by hand, no vision model |
| 2026-12-24 | my-neighbor-is-a-woodpecker | monologue | 20s | approved | yes |  | looked: the owl rises into view on 'I get home at five' |
| 2026-12-24 | animals-ranked-as-your-boss | joke_ranking | 36s | approved | yes |  | looked: a Canada goose and a nutria, both named correctly |
| 2026-12-24 | my-neighbor-is-a-woodpecker | monologue | 20s | rejected | yes |  | opens on an empty tree hole |
| 2026-12-24 | animals-ranked-as-life-coaches | joke_ranking | 37s | approved | yes |  | looked: it is a nutria, not an otter |
| 2026-12-24 | animals-ranked-as-new-neighbors | joke_ranking | 36s | approved | yes |  | lines written by hand |
| 2026-12-24 | animals-ranked-as-your-waiter | joke_ranking | 37s | approved | yes |  | lines written by hand |
| 2026-12-24 | animals-ranked-as-tour-guides | joke_ranking | 36s | approved | yes |  | lines written by hand |
| 2026-12-24 | animals-ranked-as-your-doctor | joke_ranking | 36s | approved | yes |  | lines written by hand |
| 2026-12-24 | animals-ranked-as-your-boss | joke_ranking | 36s | rejected | yes |  | the capybara is really a nutria |
| 2026-12-24 | animals-ranked-as-coworkers | joke_ranking | 37s | approved | yes |  | lines written by hand |
| 2026-12-24 | animals-ranked-as-blind-dates | joke_ranking | 35s | approved | yes |  | lines written by hand |
| 2026-12-24 | animals-ranked-as-detectives | joke_ranking | 36s | approved | yes |  | lines written by hand |
| 2026-12-24 | i-quit-my-diet-on-day-one | monologue | 18s | approved | yes |  | lines written by hand |
| 2026-12-24 | i-buried-nine-hundred-nuts | monologue | 19s | approved | yes |  | looked: squirrel is small in some shots but clear |
| 2026-12-24 | they-put-me-in-charge | monologue | 18s | approved | yes |  | lines written by hand |
| 2026-12-24 | i-only-repeat-what-i-hear | monologue | 18s | approved | yes |  | looked: parrot is small in one shot but clear |
| 2026-12-24 | i-teach-yoga-for-beginners | monologue | 20s | approved | yes |  | lines written by hand |
| 2026-12-24 | animals-ranked-as-gym-partners | joke_ranking | 35s | approved | yes |  | looked: a llama or alpaca, not a sheep |
| 2026-12-24 | we-went-for-a-short-run | monologue | 20s | approved | yes |  | lines written by hand |
| 2026-12-24 | animals-ranked-as-your-doctor | joke_ranking | 36s | rejected | yes |  | the owl turns away during a joke about its face |
| 2026-12-24 | my-neighbor-is-a-woodpecker | monologue | 20s | rejected | yes |  | the title covers the owl's face |
| 2026-12-24 | animals-ranked-as-babysitters | joke_ranking | 35s | approved | yes |  | looked: all five animals are right; the check had crashed |
| 2026-12-24 | he-asked-me-for-a-ride | monologue | 19s | approved | yes |  | lines written by hand |
| 2026-12-24 | somebody-wore-the-same-suit | monologue | 19s | approved | yes |  | lines written by hand |
| 2026-12-24 | animals-ranked-as-your-boss | joke_ranking | 36s | rejected | yes |  | the capybara clip is an empty riverbed |
| 2026-12-24 | animals-ranked-as-roommates | joke_ranking | 37s | approved | yes |  | lines written by hand |
| 2026-12-24 | i-was-challenged-to-a-race | monologue | 18s | approved | yes |  | lines written by hand |
| 2026-12-24 | i-make-the-sun-come-up | monologue | 16s | approved | yes |  | lines written by hand |
| 2026-12-24 | my-doctor-said-get-some-sun | monologue | 18s | approved | yes |  | lines written by hand |
| 2026-12-24 | i-sleep-twenty-hours-a-day | monologue | 21s | approved | yes |  | looked: one koala, counted across frames |
| 2026-12-24 | animals-ranked-as-your-lawyer | joke_ranking | 35s | approved | yes |  | looked: a husky, not a wolf; llama is visible |
| 2026-12-24 | they-call-me-stubborn | monologue | 20s | approved | yes |  | looked: one donkey, counted across frames |
| 2026-12-24 | animals-ranked-as-wedding-guests | joke_ranking | 36s | approved | yes |  | lines written by hand |
| 2026-12-24 | animals-ranked-as-getaway-drivers | joke_ranking | 36s | approved | yes |  | lines written by hand |
| 2026-12-24 | my-tenant-has-never-paid-rent | monologue | 19s | approved | yes |  | lines written by hand |
| 2026-12-24 | i-work-in-home-security | monologue | 19s | approved | yes |  | lines written by hand |
| 2026-12-24 | i-am-on-lookout-duty | monologue | 17s | approved | yes |  | lines written by hand |
| 2026-12-24 | the-goose-who-bought-a-lake | monologue | 19s | approved | yes |  | looked: it is a domestic goose, not a duck |
| 2026-12-24 | animals-ranked-as-airline-passengers | joke_ranking | 36s | approved | yes |  | looked: tortoise called a turtle |
| 2026-12-24 | my-neighbor-is-a-woodpecker | monologue | 20s | rejected | yes |  | 2-5 different animals play one character |
| 2026-12-24 | animals-ranked-as-your-lawyer | joke_ranking | 35s | rejected | yes |  | the owl's head is out of frame |
| 2026-12-24 | animals-ranked-as-wedding-guests | joke_ranking | 36s | rejected | yes |  | the cow is a speck in the distance |
| 2026-12-24 | animals-ranked-as-airline-passengers | joke_ranking | 36s | rejected | yes |  | the sloth is a sloth bear |
| 2026-12-24 | they-call-me-stubborn | monologue | 19s | rejected | yes |  | 2-5 different animals play one character |
| 2026-12-24 | he-asked-me-for-a-ride | monologue | 19s | rejected | yes |  | 2-5 different animals play one character |
| 2026-12-24 | somebody-wore-the-same-suit | monologue | 19s | rejected | yes |  | 2-5 different animals play one character |
| 2026-12-24 | my-tenant-has-never-paid-rent | monologue | 20s | rejected | yes |  | 2-5 different animals play one character |
| 2026-12-24 | the-goose-who-bought-a-lake | monologue | 19s | rejected | yes |  | 2-5 different animals play one character |
| 2026-12-24 | the-tuesday-crumb-tax | monologue |  | rejected | no |  | showed flocks, story is about one pigeon; ending didn't land |
