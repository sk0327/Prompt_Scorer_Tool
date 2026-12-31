# Where each term from the brief lives

| Term | In prompt_set.json | Values here |
|---|---|---|
| Persona | personas | lives alone, couple with children, shares a flat, student, retired couple, remote worker, gamer, home business owner |
| Attribute | personas.attributes, prompts.details | age, profile, monthly_bill |
| Intent | prompts.intent | lower monthly cost, faster speed, fewer dropouts |
| Trigger | prompts.trigger | contract ending, price rise, moving home, connection keeps dropping |
| Prompt set | the whole file | dev, holdout, spread |
| Prompt type | prompts.category | keyword 4-10 words, standard 10-28 (one question), conversational 8-35 (first person with reason) |

Planted faults: missing_detail, wrong_detail, missing_intent, missing_trigger, contradiction, repetition, similarity, spread.
The values above are for home broadband. Every other domain lists its own in scripts/domains/<code>.json
(bank, cloud, fmcg, health, hi, wealth). All data is synthetic. Do not tune on holdout.
