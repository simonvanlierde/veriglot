# M5: precision on real errors

The [planted-error benchmark](benchmark.md) measures recall on errors put in on purpose. M5 asks
the opposite question on real translations: of the strings a model review flags, how many do
native speakers call a real error? Raters do not see any model output.

## Input: a frozen review run

The input is the 2026-11-15 run of `review-model --with-checks` with Qwen3.8 27B and Gemma 4
26B-A4B (weights, server and request settings as in [the benchmark's runs table](benchmark.md#runs))
over the source app's English catalog and its eight translations (de, es, fr, it, ja, nl, pt-PT,
zh-Hans) at app commit `cb22419`. A later change in the app rewrote some of the strings the
models flagged, so M5 samples from that snapshot and never from the app's current catalogs.
`bench sample` records the SHA-256 of every catalog, review CSV and stderr log it read in
`manifest.json`; the M5 sample's values are:

| Input | SHA-256 |
|---|---|
| en (source) | `8f6d8c194dc62a51ea1e8a578d64e41cc72e3ab8414e0223d1ad6e727affa075` |
| de | `38195718fd400263559e605e024507c37798e8915b56a8ab7218bba0a055cf48` |
| es | `5417256d647e52e85f3ed3882f093ab6ec041f33dc499c722292c52c475879a9` |
| fr | `03173a8400b5551934f7187239579377cbd9ec8c040313e2a3882782e439eb2e` |
| it | `68f44f9064d6c34f2364476d038b19ba5b7e1831b46a1dfeffe9bb9f4a5aaaac` |
| ja | `1c7c383e20fbe6391551b172349df5dc3915c9b4ce3660f3630c1e3ddc863a09` |
| nl | `1976f43d3dfe988d55a55538c9203f88548d900f54576a0eaac46ce93e40e0e4` |
| pt-PT | `21f4c7f604de246e71b565ecd0ca0ea7bcf28294861ec69cfd5a9c8f53090d5c` |
| zh-Hans | `6b2696632f2cc29822f245d5673df63c9f90d87ae4dced1e8bd00199e7fb432b` |
| Qwen review CSV | `0566227e77805e20b54a528c1935b50c3809c670e66e53f976171467abe42f6b` |
| Gemma review CSV | `8ce65c2185071515bb9a254c20fe66dcee8de904549a5d220c993c06e284c3bd` |
| Qwen stderr | `1e21344f8b96c71631f5ce4948c0c4d15e9fde35b957d08c0d58ad1145743d7a` |
| Gemma stderr | `1c0453cc00649fec9eaf758d180692826ad071ede0e142cefb4e80eb59cacff8` |

The files stay under the git-ignored `data/m5/`; check them with `sha256sum` before rating starts.

## Sample

`bench sample` puts every non-empty translated string in one stratum per language, by who
flagged it: `qwen`, `gemma`, `gemma+qwen`, `checks` (the deterministic checks alone) or `none`.
A string a model failed to answer is left out (6 strings across the 8 languages). It draws up to
30 strings per stratum with seed `20261215`, so the small `qwen` and `checks` strata are taken
whole and each language gets 94 to 104 rows. Each sheet is shuffled and holds no model output;
`key.jsonl` maps rows back to strata, flags and weights and goes to nobody who rates.

The `none` stratum is there to show what the models miss and to keep raters from learning that
every row is suspect; it does not enter precision. Its 30 strings are about 30 of the 98 rows a
rater sees, which is enough for both jobs. As a miss rate, 30 strings give a 95% interval of
at most plus or minus 17 points per language and 6 points pooled over the 240 strings of
8 languages; that is enough to tell "models miss little" from "models miss a lot", the only use the
figure has. As a decoy, it is not the only one: many flagged strings are not errors either (16
of 20 rows in the dry run), so most rows a rater sees are fine whatever the `none` share. More
`none` rows would add work for every rater for a secondary figure.

## Raters and scoring

Two or more native raters per language fill the sheet independently, following
[the rater instructions](m5-rater-instructions.md). `bench precision` reports, per language and arm:

- **Precision**: the share of the arm's flagged strings that raters call a real error. Strata
  are drawn at different rates, so each row counts with weight population/sampled, and the 95%
  interval is a Wilson interval on Kish's effective sample size. `strict` counts a string as
  real when every rater says so, `lenient` when any does.
- **Agreement**: Cohen's kappa per rater pair on the yes/no label.
- **Park rule**: fewer than 1 in 3 flags real parks the model review. Decided 11 Dec 2026,
  before any real rating, and open to change until the first sheet comes back:
  - The verdict is judged once per arm, on the result pooled over all languages (the `all`
    table). Per language, with an effective sample of about 4 to 7 flags, the interval almost
    always spans 1/3, so per-language results are reported but carry no verdict.
  - It uses the 95% Wilson interval, not the point estimate: `park` when the upper bound of
    the lenient precision is under 1/3, `keep` when the lower bound of the strict precision is
    above 1/3, otherwise `inconclusive`. With one rater, strict and lenient are the same.
  - The `checks` arm gets no verdict: it is not a model review, so there is nothing to park.

Confirmed errors: if the app's own maintainers acted on some model flags between `cb22419`
and the later change above, those strings are known errors without a rater. Whether they did
is not checked yet. `bench precision --confirmed FILE` takes such a list, one `locale:key` per
line, and counts each listed string as real for every arm that flagged it, rated or not. Make
the list before results are read; the report gives how many sampled strings it matched.

An `--arm` review CSV with no flags at all is refused: an empty file is far more likely a
failed run than a model that found nothing.

Precision is per string: a flagged string whose error the raters put in another category than
the model's kind still counts as a hit. Kind agreement is a secondary analysis, not computed yet.

## Baseline arms

- **Checks only**: the deterministic checks, already an arm in the key.
- **GEMBA-MQM-style prompt** (`review-model --prompt gemba-mqm`, prompt SHA-256
  `4463cda40dd5daac3f2886ae03eabab8c138f1e854403e49f9834c8629bb785c`): the zero-shot MQM
  prompt of GEMBA-MQM, with its categories mapped onto veriglot's finding kinds and no glossary or
  style rule. It runs after sampling, without `--with-checks`, on the same frozen catalogs, and
  `bench precision --arm` scores it on the rated rows. Its flags did not shape the sample, so
  its precision is measured only on the strings the strata hold; read it next to the `none`
  stratum. A string the baseline failed to answer counts as not flagged.

The baseline run, one model at a time on the benchmark server:

```sh
for m in qwen gemma; do  # served as in the 2026-11-15 run, with that run's server flags
  node-serve vllm <snapshot dir of $m> $m -- \
    veriglot review-model data/m5/catalogs/en/messages.po data/m5/catalogs/{de,es,fr,it,ja,nl,pt-PT,zh-Hans}/messages.po \
      --base-url "$NODE_SERVE_URL" --model $m --prompt gemba-mqm --concurrency 16 --format csv \
      --extra-body '{"chat_template_kwargs": {"enable_thinking": false}}' \
      --log data/m5/gemba-$m.log.jsonl >data/m5/gemba-$m.csv 2>data/m5/gemba-$m.stderr.log
done
```

## Judge-family rule

No model may judge output from its own model family. Human raters are the only judges of
record in M5. Should a model judge be added (to pre-screen rows, settle a rater tie or stand
in for a missing language), it must come from a family other than every reviewer it scores and
other than whatever wrote the translations; the latter is not recorded for this app, so such a
judge needs that provenance first. The GEMBA-MQM-style arm is a reviewer scored by the raters,
not a judge.

## Error spans (option)

The sheet's `span` column lets a rater copy the erroneous words, in the style of error-span
annotation. It is optional and the scorer ignores it. With spans from both raters and the
model findings' quoted text, a later analysis can count a flag as a hit only when it points at
the same words; that would turn per-string precision into per-error precision and needs a
span-matching rule decided before the results are read.

## Reproduce

```sh
veriglot bench sample data/m5/catalogs/en/messages.po data/m5/catalogs/{de,es,fr,it,ja,nl,pt-PT,zh-Hans}/messages.po \
  --review qwen=data/m5/qwen/review.csv --review gemma=data/m5/gemma/review.csv \
  --failed qwen=data/m5/qwen/stderr.log --failed gemma=data/m5/gemma/stderr.log \
  --out data/m5/sample --seed 20261215 --per-stratum 30
veriglot bench precision data/m5/sample/key.jsonl \
  --rating r1=data/m5/rated/sheet-nl-r1.csv --rating r2=data/m5/rated/sheet-nl-r2.csv \
  --arm gemba-qwen=data/m5/gemba-qwen.csv --arm gemba-gemma=data/m5/gemba-gemma.csv
```

The same inputs and seed give byte-identical sheets and key.

## Results

None yet: the sheets go to raters in January 2027.
