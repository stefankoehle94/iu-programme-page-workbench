# Clean-state proof, 2026-12-02

Fresh copy at commit db1a835 with empty data/sources, data/facts, data/decisions. One command: `python -m pipeline.run facts --all --fetch`. Exit 0.

## Source rules per programme (from the run log)
```
=== soziale-arbeit
  source rule berufenet_study_subject: source — the one result whose title is the name: 'Soziale Arbeit (grundständig)'
  source rule kmk_hochschulzugang: source — topic page for every programme
  source rule bafoeg_was_wird_gefoerdert: source — topic page for every programme
  source rule hochschulkompass_institution: none — www.hochschulkompass.de answers 503 to robots; no verifiable search address
  source rule akkreditierungsrat_programme: none — the Akkreditierungsrat database blocks robots (robots.txt); only a hand-saved page can prove it
20 sources for soziale-arbeit
=== psychologie
  source rule berufenet_study_subject: source — the one result whose title is the name: 'Psychologie (grundständig)'
  source rule kmk_hochschulzugang: source — topic page for every programme
  source rule bafoeg_was_wird_gefoerdert: source — topic page for every programme
  source rule hochschulkompass_institution: none — www.hochschulkompass.de answers 503 to robots; no verifiable search address
  source rule akkreditierungsrat_programme: none — the Akkreditierungsrat database blocks robots (robots.txt); only a hand-saved page can prove it
19 sources for psychologie
=== betriebswirtschaftslehre
  source rule berufenet_study_subject: source — the one result whose title is the name: 'Betriebswirtschaftslehre, Business Administration (grundständig)'
  source rule kmk_hochschulzugang: source — topic page for every programme
  source rule bafoeg_was_wird_gefoerdert: source — topic page for every programme
  source rule hochschulkompass_institution: none — www.hochschulkompass.de answers 503 to robots; no verifiable search address
  source rule akkreditierungsrat_programme: none — the Akkreditierungsrat database blocks robots (robots.txt); only a hand-saved page can prove it
20 sources for betriebswirtschaftslehre
=== gesundheitsmanagement
  source rule berufenet_study_subject: source — the one result whose title is the name: 'Gesundheitsmanagement, -ökonomie (grundständig)'
  source rule kmk_hochschulzugang: none — robots.txt could not be read (https://www.kmk.org/bildungsministerkonferenz/vertiefende-bildungsinhalte/berufliche-bildung/hochschulreife-ueber-berufliche-bildungsgaenge.html)
  source rule bafoeg_was_wird_gefoerdert: source — topic page for every programme
  source rule hochschulkompass_institution: none — www.hochschulkompass.de answers 503 to robots; no verifiable search address
  source rule akkreditierungsrat_programme: none — the Akkreditierungsrat database blocks robots (robots.txt); only a hand-saved page can prove it
19 sources for gesundheitsmanagement
=== wirtschaftspsychologie
  source rule berufenet_study_subject: source — the one result whose title is the name: 'Wirtschaftspsychologie (grundständig)'
  source rule kmk_hochschulzugang: source — topic page for every programme
  source rule bafoeg_was_wird_gefoerdert: source — topic page for every programme
  source rule hochschulkompass_institution: none — www.hochschulkompass.de answers 503 to robots; no verifiable search address
  source rule akkreditierungsrat_programme: none — the Akkreditierungsrat database blocks robots (robots.txt); only a hand-saved page can prove it
20 sources for wirtschaftspsychologie
```


Same rules for every programme (config/fact_fields.yaml, config/sources.yaml, config/source_rules.yaml). Number = accepted facts; otherwise the gap's reason.

| field | authority | soziale-arbeit | psychologie | betriebswirtschaftslehre | gesundheitsmanagement | wirtschaftspsychologie |
|---|---|---|---|---|---|---|
| admission_abitur | iu | 1 | 1 | 1 | 1 | 1 |
| admission_ohne_abitur | iu | 8 | 8 | 7 | 9 | 8 |
| admission_legal_basis | external | 2 | 2 | 2 | gap: no independent official source checked; no source by rule: kmk_hochschulzugang: robots.txt | 2 |
| nc | iu | 1 | 1 | 1 | 1 | 1 |
| price | iu | 3 | gap: proposed, but every proposal failed the checks: claim: the fact names the study model 'Dua | gap: proposed, but every proposal failed the checks: claim: the fact names the study model 'Dua | 3 | gap: proposed, but every proposal failed the checks: claim: the fact names the study model 'Dua |
| trial_month | iu | 1 | 1 | 1 | 1 | 1 |
| funding | iu | 5 | 4 | 5 | 5 | 4 |
| public_funding | external | 1 | 1 | 1 | 1 | 1 |
| duration | iu | 5 | 1 | 1 | 4 | gap: proposed, but every proposal failed the checks: claim: the fact names the study model 'Fer |
| study_start | iu | 2 | 1 | 2 | 1 | 1 |
| exam_format | iu | 3 | 3 | 3 | 3 | 3 |
| state_recognition | external | gap: independent source checked (src_kmk-org_bildungsministerkonferenz_vertiefende-bildungsinha | gap: independent source checked (src_kmk-org_bildungsministerkonferenz_vertiefende-bildungsinha | gap: independent source checked (src_kmk-org_bildungsministerkonferenz_vertiefende-bildungsinha | gap: no independent official source checked; no source by rule: hochschulkompass_institution: w | gap: independent source checked (src_kmk-org_bildungsministerkonferenz_vertiefende-bildungsinha |
| accreditation | external | gap: no independent official source checked; no source by rule: akkreditierungsrat_programme: t | gap: no independent official source checked; no source by rule: akkreditierungsrat_programme: t | gap: no independent official source checked; no source by rule: akkreditierungsrat_programme: t | gap: no independent official source checked; no source by rule: akkreditierungsrat_programme: t | gap: no independent official source checked; no source by rule: akkreditierungsrat_programme: t |
| degree | iu | 1 | 2 | 3 | 1 | 1 |
| ects | iu | 3 | 1 | 2 | 2 | 1 |
| career_fields | external | 3 | 3 | 1 | 2 | 4 |
| next_degree | external | gap: independent source checked (src_kmk-org_bildungsministerkonferenz_vertiefende-bildungsinha | gap: independent source checked (src_kmk-org_bildungsministerkonferenz_vertiefende-bildungsinha | gap: independent source checked (src_kmk-org_bildungsministerkonferenz_vertiefende-bildungsinha | gap: no independent official source checked | gap: independent source checked (src_kmk-org_bildungsministerkonferenz_vertiefende-bildungsinha |
| contents | iu | gap: not found in sources | gap: not found in sources | gap: not found in sources | 2 | 2 |
| specialisations | iu | 3 | 2 | 1 | gap: not found in sources | 2 |
| modules_per_semester | iu | gap: proposed, but every proposal failed the checks: claim: the fact names the study model 'Dua | gap: proposed, but every proposal failed the checks: claim: the fact names the study model 'Dua | gap: proposed, but every proposal failed the checks: claim: the fact names the study model 'Dua | gap: proposed, but every proposal failed the checks: claim: the fact names the study model 'Dua | gap: proposed, but every proposal failed the checks: claim: the fact names the study model 'Dua |
| practice | iu | 1 | gap: proposed, but every proposal failed the checks: claim: the fact names the study model 'Fer | 1 | 2 | gap: proposed, but every proposal failed the checks: claim: the fact names the study model 'Dua |
| learning_method | iu | 1 | gap: proposed, but every proposal failed the checks: claim: the fact names the study model 'Dua | 1 | 1 | gap: proposed, but every proposal failed the checks: claim: the fact names the study model 'Dua |
| semester_abroad | iu | gap: not found in sources | gap: not found in sources | gap: not found in sources | 1 | gap: not found in sources |
| study_models | iu | 1 | 1 | 1 | gap: proposed, but every proposal failed the checks: claim: the fact names the study model 'Dua | 1 |

## Totals

| programme | accepted | gaps | per-model gaps | open exceptions |
|---|---|---|---|---|
| soziale-arbeit | 45 | 6 | 11 | 1 |
| psychologie | 32 | 9 | 8 | 2 |
| betriebswirtschaftslehre | 34 | 7 | 11 | 2 |
| gesundheitsmanagement | 40 | 7 | 2 | 1 |
| wirtschaftspsychologie | 33 | 9 | 14 | 3 |
