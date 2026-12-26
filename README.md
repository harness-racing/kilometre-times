# Compare harness racing times fairly

A trotter runs 1:13.7 at one racecourse and another runs 1:14.9 somewhere else. Which is faster? The raw kilometre times cannot say: the racecourse, the distance, the start and the weather are all in them. This tool takes those out and puts every time on one scale, so two horses that never met can be compared.

The results come from the [Harness Racing API](https://harnessracingapi.com), with trotting and pacing from 19 countries. The scale is plain Python with nothing to install beside it, and works on your own times too.

[Website](https://harnessracingapi.com) · [Documentation](https://harnessracingapi.com/documentation) · [Get a free key](https://harnessracingapi.com/account) · [Plans](https://harnessracingapi.com/pricing) · [Support](https://harnessracingapi.com/support)

```bash
pip install git+https://github.com/harness-racing/kilometre-times
kilometre-times rate --country SE
```

## Contents

- [Quick start](#quick-start)
- [What it prints](#what-it-prints)
- [Choices](#choices)
- [How the scale works](#how-the-scale-works)
- [How it is checked](#how-it-is-checked), and [what it found](#what-it-found)
- [Use the scale in your own code](#use-the-scale-in-your-own-code)
- [The API calls it makes](#the-api-calls-it-makes)
- [Questions](#questions)

## Quick start

1. Get a [free key](https://harnessracingapi.com/account). No card is needed.
2. Set it as `HARNESS_API_KEY`, or paste it when asked. It is not kept.
3. On the free key, add yesterday's results to a file each day. After a month or so there is enough for a scale:

```bash
kilometre-times yesterday --country SE --file runs.jsonl
kilometre-times rate --file runs.jsonl
```

4. Or read whole months at once, on the [Archive plan](https://harnessracingapi.com/pricing):

```bash
kilometre-times rate --country SE --from 2026-09-01
kilometre-times compare "First Horse" "Second Horse" --country SE
```

Python 3.9 or newer.

## What it prints

- **`rate`:** the fastest horses by fair time, beside their average and best raw times. Then what each racecourse adds or takes off, and how well the scale did on races it had not seen.
- **`compare`:** two horses, their fair times, what each of their runs was worth, and the gap in seconds a kilometre and in metres over 2,100. When the gap is inside the doubt, it says it is too close to call.
- **`yesterday`:** the fastest winners in raw times, and what was added to your file.

## Choices

| Choice | What it does |
|---|---|
| `--country NO` | Two letters. Sweden when left out |
| `--from 2026-06-01` | The first day to count. 120 days before the last when left out |
| `--to 2026-09-30` | The last day to count. Yesterday when left out |
| `--file runs.jsonl` | Keep the runs in a file. Later runs use it and make no calls, unless you ask for days |
| `--runs 8` | The fewest runs for a place in the table. 5 when left out |
| `--top 50` | How many horses in the table. 20 when left out |
| `--json` | The whole answer as JSON |

## How the scale works

Every kilometre time is taken to be a sum:

```
time = average + horse + distance and start + racecourse + that day there + that race
```

All the parts are worked out together from all the runs. Horses that ran at two racecourses show how those racecourses differ, so a fast racecourse is not mistaken for fast horses.

- **A fair time** is the horse's own part, given for the most usual kind of race at an average racecourse.
- **Little evidence counts for little.** A racecourse, day or horse seen only a few times stays close to the average until there is more to go on.
- **Left out:** horses that galloped, were disqualified or finished more than five seconds a kilometre behind the winner, and races won in more than 1:25, which are mostly pony races.

It is all in [`scale.py`](src/kilometre_times/scale.py). Change a number and run it again to see whether the check gets better or worse.

## How it is checked

The last fifth of the days is set aside, and the scale is built from the days before. Then, for each pair of horses that met in the days set aside, it asks which one the scale called faster and which one was. The same question goes to each horse's average raw time and best raw time. A pair counts when both horses had at least three runs before.

### What it found

Sweden, 1 July to 30 November 2026: 25,374 runs by 6,825 horses in 3,016 races. The scale was built on the days up to 30 October and asked about the 474 races after that.

| Which horse is faster, going by | Right in |
|---|---|
| Fair time | 65.1% of 8,180 pairs |
| Average raw time | 64.0% |
| Best raw time | 61.7% |

The gain over a plain average is small, because most horses meet others from the same racecourses. It matters more when two horses have raced in different places. This is what a racecourse did to a time, in seconds a kilometre:

| Racecourse | Runs | Against the average racecourse |
|---|---|---|
| Jägersro | 1,545 | 0.79 faster |
| Solvalla | 2,394 | 0.73 faster |
| Åby | 1,513 | 0.42 faster |
| Romme | 1,196 | 0.02 faster |
| Bergsåker | 1,127 | 0.35 slower |
| Boden | 1,244 | 0.64 slower |

So 1:13.0 at Boden is worth about as much as 1:11.6 at Jägersro.

## Use the scale in your own code

```python
from kilometre_times import Run, Scale, clock, seconds

scale = Scale([
    Run("race 1", "2026-06-01", "Ana", seconds("1:14.2"), "North Park", 2140, "autostart"),
    Run("race 1", "2026-06-01", "Bea", seconds("1:14.6"), "North Park", 2140, "autostart"),
    Run("race 2", "2026-06-08", "Bea", seconds("1:16.0"), "South Park", 2640, "volte"),
    Run("race 2", "2026-06-08", "Cat", seconds("1:16.3"), "South Park", 2640, "volte"),
])

clock(scale.fair("Ana"))      # her fair time
scale.doubt("Ana")            # how far it may be off, in seconds
scale.course("South Park")    # what the racecourse adds
```

For anything else in the API, such as racecards, drivers or ratings, use the [Python client](https://github.com/harness-racing/python-sdk).

## The API calls it makes

| Endpoint | For | Plan |
|---|---|---|
| [`GET /v1/archive/results`](https://harnessracingapi.com/documentation) | Every result between two days | Archive |
| [`GET /v1/results/yesterday`](https://harnessracingapi.com/documentation) | Yesterday's results | Free |

Each call brings up to 50 races from at most 31 days, and longer spans are asked for a month at a time. Over the minute's limit it waits as long as the API asks.

## Questions

**Which countries have kilometre times?** Most trotting countries do, Sweden, Norway, Finland and Denmark among them. Where results carry no kilometre time, the tool says so.

**Can I mix countries?** Yes, with one file: fetch each country into it. The scale joins two countries only through horses that raced in both, so expect more doubt between them.

**Does the API have speed figures ready made?** Yes, on the [Analyst plan](https://harnessracingapi.com/pricing). This project shows how times can be put on one scale, and lets you change how.

**Something is wrong or missing.** For the data or your account, use the [support page](https://harnessracingapi.com/support). For this tool, open an [issue](https://github.com/harness-racing/kilometre-times/issues).

## Licence

The code is MIT licensed, see [LICENSE](LICENSE). The data is under the [API's terms](https://harnessracingapi.com/terms).
