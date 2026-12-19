# Eru → English smoke-checkpoint diagnostic report

## Scope and caution

This is a diagnostic report for the one-epoch smoke checkpoint at `eru/neural/checkpoints/eru_to_english_variants_smoke.pt`. It is a pipeline-validation artifact, not evidence of translation quality. No checkpoint changes or model retraining are included.

## Checkpoint summary

| Metric | Value |
|---|---:|
| Parameters | 138,811 |
| Source vocabulary | 407 tokens |
| Target vocabulary | 251 tokens |
| Training presentations | 512 |
| Validation presentations | 128 |
| Epochs completed | 1 |
| Seed | 1729 |
| Training loss | 5.003184720474943 |
| Validation loss | 4.217434433759269 |
| Test records evaluated | 963 |
| Test exact match | 0/963 (0%) |
| Test best-reference BLEU-1 | 0.347424886755109 |

## Training loss versus validation loss

```text
Epoch 1: training loss 5.0032 | validation loss 4.2174
```

The validation loss is lower after the one smoke epoch, but the sample is small and the run is not sufficient to infer generalization. The held-out metric below includes all 963 test records and is unanimous at zero exact matches.

## 10 training examples

### Training example 1: `eru-00001`

**Generated:** The is the the the the the the the the

**Original Eru input:**
```json
{
  "act": "ASSERTION",
  "category": "basic assertions",
  "group_id": null,
  "id": "eru-00001",
  "reified": {
    "form": "single",
    "statements": [
      {
        "object": "FARMER",
        "predicate": "IS_A",
        "subject": "LEILA"
      }
    ]
  },
  "split": "train",
  "target": "ACT:\nASSERTION\n\nGRAPH:\n(LEILA)-[:IS_A]->(FARMER)\n\nREIFIED:\nSUBJECT = LEILA\nPREDICATE = IS_A\nOBJECT = FARMER"
}
```

**Reference English variants:**
- Leila is a farmer.
- It is the case that leila is a farmer.
- The fact is that leila is a farmer.

### Training example 2: `eru-00002`

**Generated:** The is the the the the the the the

**Original Eru input:**
```json
{
  "act": "ASSERTION",
  "category": "basic assertions",
  "group_id": null,
  "id": "eru-00002",
  "reified": {
    "form": "single",
    "statements": [
      {
        "object": "DRY",
        "predicate": "HAS_PROPERTY",
        "subject": "KEY"
      }
    ]
  },
  "split": "train",
  "target": "ACT:\nASSERTION\n\nGRAPH:\n(KEY)-[:HAS_PROPERTY]->(DRY)\n\nREIFIED:\nSUBJECT = KEY\nPREDICATE = HAS_PROPERTY\nOBJECT = DRY"
}
```

**Reference English variants:**
- The key is dry.
- It is the case that the key is dry.
- The fact is that the key is dry.

### Training example 3: `eru-00003`

**Generated:** The is the the the the the the the the

**Original Eru input:**
```json
{
  "act": "ASSERTION",
  "category": "basic assertions",
  "group_id": null,
  "id": "eru-00003",
  "reified": {
    "form": "single",
    "statements": [
      {
        "object": "SAFE",
        "predicate": "HAS_PROPERTY",
        "subject": "WALL"
      }
    ]
  },
  "split": "train",
  "target": "ACT:\nASSERTION\n\nGRAPH:\n(WALL)-[:HAS_PROPERTY]->(SAFE)\n\nREIFIED:\nSUBJECT = WALL\nPREDICATE = HAS_PROPERTY\nOBJECT = SAFE"
}
```

**Reference English variants:**
- The wall is safe.
- It is the case that the wall is safe.
- The fact is that the wall is safe.

### Training example 4: `eru-00004`

**Generated:** The is the the the the the the the the

**Original Eru input:**
```json
{
  "act": "ASSERTION",
  "category": "basic assertions",
  "group_id": null,
  "id": "eru-00004",
  "reified": {
    "form": "single",
    "statements": [
      {
        "object": "SHELF",
        "predicate": "BEHIND",
        "subject": "CAT"
      }
    ]
  },
  "split": "train",
  "target": "ACT:\nASSERTION\n\nGRAPH:\n(CAT)-[:BEHIND]->(SHELF)\n\nREIFIED:\nSUBJECT = CAT\nPREDICATE = BEHIND\nOBJECT = SHELF"
}
```

**Reference English variants:**
- The cat is behind the shelf.
- It is the case that the cat is behind the shelf.
- The fact is that the cat is behind the shelf.

### Training example 5: `eru-00005`

**Generated:** The is the the the the the the the the

**Original Eru input:**
```json
{
  "act": "ASSERTION",
  "category": "basic assertions",
  "group_id": null,
  "id": "eru-00005",
  "reified": {
    "form": "single",
    "statements": [
      {
        "object": "BLUE",
        "predicate": "HAS_PROPERTY",
        "subject": "TRUCK"
      }
    ]
  },
  "split": "train",
  "target": "ACT:\nASSERTION\n\nGRAPH:\n(TRUCK)-[:HAS_PROPERTY]->(BLUE)\n\nREIFIED:\nSUBJECT = TRUCK\nPREDICATE = HAS_PROPERTY\nOBJECT = BLUE"
}
```

**Reference English variants:**
- The truck is blue.
- It is the case that the truck is blue.
- The fact is that the truck is blue.

### Training example 6: `eru-00006`

**Generated:** The is the the the the the the the

**Original Eru input:**
```json
{
  "act": "ASSERTION",
  "category": "basic assertions",
  "group_id": null,
  "id": "eru-00006",
  "reified": {
    "form": "single",
    "statements": [
      {
        "object": "EAGLE",
        "predicate": "LIKE",
        "subject": "SAM"
      }
    ]
  },
  "split": "train",
  "target": "ACT:\nASSERTION\n\nGRAPH:\n(SAM)-[:LIKE]->(EAGLE)\n\nREIFIED:\nSUBJECT = SAM\nPREDICATE = LIKE\nOBJECT = EAGLE"
}
```

**Reference English variants:**
- Sam likes the eagle.
- It is the case that sam likes the eagle.
- The fact is that sam likes the eagle.

### Training example 7: `eru-00007`

**Generated:** The is the the the the the the the

**Original Eru input:**
```json
{
  "act": "ASSERTION",
  "category": "basic assertions",
  "group_id": null,
  "id": "eru-00007",
  "reified": {
    "form": "single",
    "statements": [
      {
        "object": "BIRD",
        "predicate": "IS_A",
        "subject": "OWL"
      }
    ]
  },
  "split": "train",
  "target": "ACT:\nASSERTION\n\nGRAPH:\n(OWL)-[:IS_A]->(BIRD)\n\nREIFIED:\nSUBJECT = OWL\nPREDICATE = IS_A\nOBJECT = BIRD"
}
```

**Reference English variants:**
- The owl is a bird.
- It is the case that the owl is a bird.
- The fact is that the owl is a bird.

### Training example 8: `eru-00008`

**Generated:** The is the the the the the the the

**Original Eru input:**
```json
{
  "act": "ASSERTION",
  "category": "basic assertions",
  "group_id": null,
  "id": "eru-00008",
  "reified": {
    "form": "single",
    "statements": [
      {
        "object": "STRUCTURE",
        "predicate": "IS_A",
        "subject": "TOWER"
      }
    ]
  },
  "split": "train",
  "target": "ACT:\nASSERTION\n\nGRAPH:\n(TOWER)-[:IS_A]->(STRUCTURE)\n\nREIFIED:\nSUBJECT = TOWER\nPREDICATE = IS_A\nOBJECT = STRUCTURE"
}
```

**Reference English variants:**
- The tower is a structure.
- It is the case that the tower is a structure.
- The fact is that the tower is a structure.

### Training example 9: `eru-00009`

**Generated:** The is the the the the the the the

**Original Eru input:**
```json
{
  "act": "ASSERTION",
  "category": "basic assertions",
  "group_id": null,
  "id": "eru-00009",
  "reified": {
    "form": "single",
    "statements": [
      {
        "object": "ELEVATOR",
        "predicate": "CHECK",
        "subject": "HANA"
      }
    ]
  },
  "split": "train",
  "target": "ACT:\nASSERTION\n\nGRAPH:\n(HANA)-[:CHECK]->(ELEVATOR)\n\nREIFIED:\nSUBJECT = HANA\nPREDICATE = CHECK\nOBJECT = ELEVATOR"
}
```

**Reference English variants:**
- Hana checks the elevator.
- It is the case that hana checks the elevator.
- The fact is that hana checks the elevator.

### Training example 10: `eru-00010`

**Generated:** The is the the the the the the the

**Original Eru input:**
```json
{
  "act": "ASSERTION",
  "category": "basic assertions",
  "group_id": null,
  "id": "eru-00010",
  "reified": {
    "form": "single",
    "statements": [
      {
        "object": "REPORT",
        "predicate": "WRITE",
        "subject": "YUSUF"
      }
    ]
  },
  "split": "train",
  "target": "ACT:\nASSERTION\n\nGRAPH:\n(YUSUF)-[:WRITE]->(REPORT)\n\nREIFIED:\nSUBJECT = YUSUF\nPREDICATE = WRITE\nOBJECT = REPORT"
}
```

**Reference English variants:**
- Yusuf writes the report.
- It is the case that yusuf writes the report.
- The fact is that yusuf writes the report.

## 20 held-out examples

### Held-out example 1: `eru-00021`

**Generated:** The is the the the the the the the

**Original Eru input:**
```json
{
  "act": "ASSERTION",
  "category": "basic assertions",
  "group_id": null,
  "id": "eru-00021",
  "reified": {
    "form": "single",
    "statements": [
      {
        "object": "FURNITURE",
        "predicate": "IS_A",
        "subject": "SHELF"
      }
    ]
  },
  "split": "test",
  "target": "ACT:\nASSERTION\n\nGRAPH:\n(SHELF)-[:IS_A]->(FURNITURE)\n\nREIFIED:\nSUBJECT = SHELF\nPREDICATE = IS_A\nOBJECT = FURNITURE"
}
```

**Reference English variants:**
- The shelf is a furniture.
- It is the case that the shelf is a furniture.
- The fact is that the shelf is a furniture.

### Held-out example 2: `eru-00051`

**Generated:** The is the the the the the the the

**Original Eru input:**
```json
{
  "act": "ASSERTION",
  "category": "basic assertions",
  "group_id": null,
  "id": "eru-00051",
  "reified": {
    "form": "single",
    "statements": [
      {
        "object": "HOVERING",
        "predicate": "HAS_PROPERTY",
        "subject": "DRONE"
      }
    ]
  },
  "split": "test",
  "target": "ACT:\nASSERTION\n\nGRAPH:\n(DRONE)-[:HAS_PROPERTY]->(HOVERING)\n\nREIFIED:\nSUBJECT = DRONE\nPREDICATE = HAS_PROPERTY\nOBJECT = HOVERING"
}
```

**Reference English variants:**
- The drone hovers.
- It is the case that the drone hovers.
- The fact is that the drone hovers.

### Held-out example 3: `eru-00074`

**Generated:** The is the the the the the the the

**Original Eru input:**
```json
{
  "act": "ASSERTION",
  "category": "basic assertions",
  "group_id": null,
  "id": "eru-00074",
  "reified": {
    "form": "single",
    "statements": [
      {
        "object": "FLICKERING",
        "predicate": "HAS_PROPERTY",
        "subject": "LAMP"
      }
    ]
  },
  "split": "test",
  "target": "ACT:\nASSERTION\n\nGRAPH:\n(LAMP)-[:HAS_PROPERTY]->(FLICKERING)\n\nREIFIED:\nSUBJECT = LAMP\nPREDICATE = HAS_PROPERTY\nOBJECT = FLICKERING"
}
```

**Reference English variants:**
- The lamp flickers.
- It is the case that the lamp flickers.
- The fact is that the lamp flickers.

### Held-out example 4: `eru-00099`

**Generated:** The is the the the the the the

**Original Eru input:**
```json
{
  "act": "ASSERTION",
  "category": "basic assertions",
  "group_id": null,
  "id": "eru-00099",
  "reified": {
    "form": "single",
    "statements": [
      {
        "object": "FURNITURE",
        "predicate": "IS_A",
        "subject": "TABLE"
      }
    ]
  },
  "split": "test",
  "target": "ACT:\nASSERTION\n\nGRAPH:\n(TABLE)-[:IS_A]->(FURNITURE)\n\nREIFIED:\nSUBJECT = TABLE\nPREDICATE = IS_A\nOBJECT = FURNITURE"
}
```

**Reference English variants:**
- The table is a furniture.
- It is the case that the table is a furniture.
- The fact is that the table is a furniture.

### Held-out example 5: `eru-00111`

**Generated:** The is the the the the the the the

**Original Eru input:**
```json
{
  "act": "ASSERTION",
  "category": "basic assertions",
  "group_id": null,
  "id": "eru-00111",
  "reified": {
    "form": "single",
    "statements": [
      {
        "object": "DEPARTED",
        "predicate": "HAS_PROPERTY",
        "subject": "FLIGHT"
      }
    ]
  },
  "split": "test",
  "target": "ACT:\nASSERTION\n\nGRAPH:\n(FLIGHT)-[:HAS_PROPERTY]->(DEPARTED)\n\nREIFIED:\nSUBJECT = FLIGHT\nPREDICATE = HAS_PROPERTY\nOBJECT = DEPARTED"
}
```

**Reference English variants:**
- The flight departs.
- It is the case that the flight departs.
- The fact is that the flight departs.

### Held-out example 6: `eru-00144`

**Generated:** The is the the the the the the the

**Original Eru input:**
```json
{
  "act": "ASSERTION",
  "category": "basic assertions",
  "group_id": null,
  "id": "eru-00144",
  "reified": {
    "form": "single",
    "statements": [
      {
        "object": "CLIMB",
        "predicate": "CAN",
        "subject": "LIZARD"
      }
    ]
  },
  "split": "test",
  "target": "ACT:\nASSERTION\n\nGRAPH:\n(LIZARD)-[:CAN]->(CLIMB)\n\nREIFIED:\nSUBJECT = LIZARD\nPREDICATE = CAN\nOBJECT = CLIMB"
}
```

**Reference English variants:**
- The lizard can climb.
- It is the case that the lizard can climb.
- The fact is that the lizard can climb.
- The lizard is able to climb.

### Held-out example 7: `eru-00154`

**Generated:** The is the the the the the the the

**Original Eru input:**
```json
{
  "act": "ASSERTION",
  "category": "basic assertions",
  "group_id": null,
  "id": "eru-00154",
  "reified": {
    "form": "single",
    "statements": [
      {
        "object": "HUMMING",
        "predicate": "HAS_PROPERTY",
        "subject": "SERVER"
      }
    ]
  },
  "split": "test",
  "target": "ACT:\nASSERTION\n\nGRAPH:\n(SERVER)-[:HAS_PROPERTY]->(HUMMING)\n\nREIFIED:\nSUBJECT = SERVER\nPREDICATE = HAS_PROPERTY\nOBJECT = HUMMING"
}
```

**Reference English variants:**
- The server hums.
- It is the case that the server hums.
- The fact is that the server hums.

### Held-out example 8: `eru-00160`

**Generated:** The is the the the the the the the

**Original Eru input:**
```json
{
  "act": "ASSERTION",
  "category": "basic assertions",
  "group_id": null,
  "id": "eru-00160",
  "reified": {
    "form": "single",
    "statements": [
      {
        "object": "FACTORY",
        "predicate": "LEAVE",
        "subject": "OMAR"
      }
    ]
  },
  "split": "test",
  "target": "ACT:\nASSERTION\n\nGRAPH:\n(OMAR)-[:LEAVE]->(FACTORY)\n\nREIFIED:\nSUBJECT = OMAR\nPREDICATE = LEAVE\nOBJECT = FACTORY"
}
```

**Reference English variants:**
- Omar leaves the factory.
- It is the case that omar leaves the factory.
- The fact is that omar leaves the factory.

### Held-out example 9: `eru-00172`

**Generated:** The is the the the the the the the

**Original Eru input:**
```json
{
  "act": "ASSERTION",
  "category": "basic assertions",
  "group_id": null,
  "id": "eru-00172",
  "reified": {
    "form": "single",
    "statements": [
      {
        "object": "BUSY",
        "predicate": "HAS_PROPERTY",
        "subject": "YUSUF"
      }
    ]
  },
  "split": "test",
  "target": "ACT:\nASSERTION\n\nGRAPH:\n(YUSUF)-[:HAS_PROPERTY]->(BUSY)\n\nREIFIED:\nSUBJECT = YUSUF\nPREDICATE = HAS_PROPERTY\nOBJECT = BUSY"
}
```

**Reference English variants:**
- Yusuf is busy.
- It is the case that yusuf is busy.
- The fact is that yusuf is busy.

### Held-out example 10: `eru-00185`

**Generated:** The is the the the the the the the the

**Original Eru input:**
```json
{
  "act": "ASSERTION",
  "category": "basic assertions",
  "group_id": null,
  "id": "eru-00185",
  "reified": {
    "form": "single",
    "statements": [
      {
        "object": "MATH",
        "predicate": "TEACH",
        "subject": "DAN"
      }
    ]
  },
  "split": "test",
  "target": "ACT:\nASSERTION\n\nGRAPH:\n(DAN)-[:TEACH]->(MATH)\n\nREIFIED:\nSUBJECT = DAN\nPREDICATE = TEACH\nOBJECT = MATH"
}
```

**Reference English variants:**
- Dan teaches math.
- It is the case that dan teaches math.
- The fact is that dan teaches math.

### Held-out example 11: `eru-00188`

**Generated:** is the the the is the the the the the

**Original Eru input:**
```json
{
  "act": "ASSERTION",
  "category": "basic assertions",
  "group_id": null,
  "id": "eru-00188",
  "reified": {
    "form": "single",
    "statements": [
      {
        "object": "BRIDGE",
        "predicate": "ABOVE",
        "subject": "CAMERA"
      }
    ]
  },
  "split": "test",
  "target": "ACT:\nASSERTION\n\nGRAPH:\n(CAMERA)-[:ABOVE]->(BRIDGE)\n\nREIFIED:\nSUBJECT = CAMERA\nPREDICATE = ABOVE\nOBJECT = BRIDGE"
}
```

**Reference English variants:**
- The camera is above the bridge.
- It is the case that the camera is above the bridge.
- The fact is that the camera is above the bridge.

### Held-out example 12: `eru-00189`

**Generated:** is the the is the the the the the

**Original Eru input:**
```json
{
  "act": "ASSERTION",
  "category": "basic assertions",
  "group_id": null,
  "id": "eru-00189",
  "reified": {
    "form": "single",
    "statements": [
      {
        "object": "SPIDER",
        "predicate": "LIKE",
        "subject": "PILOT"
      }
    ]
  },
  "split": "test",
  "target": "ACT:\nASSERTION\n\nGRAPH:\n(PILOT)-[:LIKE]->(SPIDER)\n\nREIFIED:\nSUBJECT = PILOT\nPREDICATE = LIKE\nOBJECT = SPIDER"
}
```

**Reference English variants:**
- The pilot likes the spider.
- It is the case that the pilot likes the spider.
- The fact is that the pilot likes the spider.

### Held-out example 13: `eru-00211`

**Generated:** The is the the the the the the the

**Original Eru input:**
```json
{
  "act": "ASSERTION",
  "category": "basic assertions",
  "group_id": null,
  "id": "eru-00211",
  "reified": {
    "form": "single",
    "statements": [
      {
        "object": "WALKING",
        "predicate": "HAS_PROPERTY",
        "subject": "ROBOT"
      }
    ]
  },
  "split": "test",
  "target": "ACT:\nASSERTION\n\nGRAPH:\n(ROBOT)-[:HAS_PROPERTY]->(WALKING)\n\nREIFIED:\nSUBJECT = ROBOT\nPREDICATE = HAS_PROPERTY\nOBJECT = WALKING"
}
```

**Reference English variants:**
- The robot walks.
- It is the case that the robot walks.
- The fact is that the robot walks.

### Held-out example 14: `eru-00223`

**Generated:** The is the the the the the the

**Original Eru input:**
```json
{
  "act": "ASSERTION",
  "category": "basic assertions",
  "group_id": null,
  "id": "eru-00223",
  "reified": {
    "form": "single",
    "statements": [
      {
        "object": "REPTILE",
        "predicate": "IS_A",
        "subject": "TURTLE"
      }
    ]
  },
  "split": "test",
  "target": "ACT:\nASSERTION\n\nGRAPH:\n(TURTLE)-[:IS_A]->(REPTILE)\n\nREIFIED:\nSUBJECT = TURTLE\nPREDICATE = IS_A\nOBJECT = REPTILE"
}
```

**Reference English variants:**
- The turtle is a reptile.
- It is the case that the turtle is a reptile.
- The fact is that the turtle is a reptile.

### Held-out example 15: `eru-00229`

**Generated:** The is the the the the the the the

**Original Eru input:**
```json
{
  "act": "ASSERTION",
  "category": "basic assertions",
  "group_id": null,
  "id": "eru-00229",
  "reified": {
    "form": "single",
    "statements": [
      {
        "object": "TOURIST",
        "predicate": "IS_A",
        "subject": "ZOE"
      }
    ]
  },
  "split": "test",
  "target": "ACT:\nASSERTION\n\nGRAPH:\n(ZOE)-[:IS_A]->(TOURIST)\n\nREIFIED:\nSUBJECT = ZOE\nPREDICATE = IS_A\nOBJECT = TOURIST"
}
```

**Reference English variants:**
- Zoe is a tourist.
- It is the case that zoe is a tourist.
- The fact is that zoe is a tourist.

### Held-out example 16: `eru-00306`

**Generated:** The is the the the the the the the

**Original Eru input:**
```json
{
  "act": "ASSERTION",
  "category": "basic assertions",
  "group_id": null,
  "id": "eru-00306",
  "reified": {
    "form": "single",
    "statements": [
      {
        "object": "MECHANIC",
        "predicate": "IS_A",
        "subject": "CAROL"
      }
    ]
  },
  "split": "test",
  "target": "ACT:\nASSERTION\n\nGRAPH:\n(CAROL)-[:IS_A]->(MECHANIC)\n\nREIFIED:\nSUBJECT = CAROL\nPREDICATE = IS_A\nOBJECT = MECHANIC"
}
```

**Reference English variants:**
- Carol is a mechanic.
- It is the case that carol is a mechanic.
- The fact is that carol is a mechanic.

### Held-out example 17: `eru-00308`

**Generated:** The is the the the the the the the

**Original Eru input:**
```json
{
  "act": "ASSERTION",
  "category": "basic assertions",
  "group_id": null,
  "id": "eru-00308",
  "reified": {
    "form": "single",
    "statements": [
      {
        "object": "WAREHOUSE",
        "predicate": "LEAVE",
        "subject": "NEIGHBOR"
      }
    ]
  },
  "split": "test",
  "target": "ACT:\nASSERTION\n\nGRAPH:\n(NEIGHBOR)-[:LEAVE]->(WAREHOUSE)\n\nREIFIED:\nSUBJECT = NEIGHBOR\nPREDICATE = LEAVE\nOBJECT = WAREHOUSE"
}
```

**Reference English variants:**
- The neighbor leaves the warehouse.
- It is the case that the neighbor leaves the warehouse.
- The fact is that the neighbor leaves the warehouse.

### Held-out example 18: `eru-00311`

**Generated:** The is the the the the the is the the the the

**Original Eru input:**
```json
{
  "act": "ASSERTION",
  "category": "basic assertions",
  "group_id": null,
  "id": "eru-00311",
  "reified": {
    "form": "single",
    "statements": [
      {
        "object": "DEPARTED",
        "predicate": "HAS_PROPERTY",
        "subject": "NURSE"
      }
    ]
  },
  "split": "test",
  "target": "ACT:\nASSERTION\n\nGRAPH:\n(NURSE)-[:HAS_PROPERTY]->(DEPARTED)\n\nREIFIED:\nSUBJECT = NURSE\nPREDICATE = HAS_PROPERTY\nOBJECT = DEPARTED"
}
```

**Reference English variants:**
- The nurse departs.
- It is the case that the nurse departs.
- The fact is that the nurse departs.

### Held-out example 19: `eru-00328`

**Generated:** The is the the the the the the

**Original Eru input:**
```json
{
  "act": "ASSERTION",
  "category": "basic assertions",
  "group_id": null,
  "id": "eru-00328",
  "reified": {
    "form": "single",
    "statements": [
      {
        "object": "ROOM",
        "predicate": "LEAVE",
        "subject": "LENA"
      }
    ]
  },
  "split": "test",
  "target": "ACT:\nASSERTION\n\nGRAPH:\n(LENA)-[:LEAVE]->(ROOM)\n\nREIFIED:\nSUBJECT = LENA\nPREDICATE = LEAVE\nOBJECT = ROOM"
}
```

**Reference English variants:**
- Lena leaves the room.
- It is the case that lena leaves the room.
- The fact is that lena leaves the room.

### Held-out example 20: `eru-00330`

**Generated:** The is the the the the the the the the

**Original Eru input:**
```json
{
  "act": "ASSERTION",
  "category": "basic assertions",
  "group_id": null,
  "id": "eru-00330",
  "reified": {
    "form": "single",
    "statements": [
      {
        "object": "BED",
        "predicate": "BELOW",
        "subject": "BATTERY"
      }
    ]
  },
  "split": "test",
  "target": "ACT:\nASSERTION\n\nGRAPH:\n(BATTERY)-[:BELOW]->(BED)\n\nREIFIED:\nSUBJECT = BATTERY\nPREDICATE = BELOW\nOBJECT = BED"
}
```

**Reference English variants:**
- The battery is under the bed.
- It is the case that the battery is under the bed.
- The fact is that the battery is under the bed.

## Worst observed outputs

The following are ranked from the smoke test results by lowest best-reference BLEU-1, with repetition used as a secondary diagnostic signal. Surface scores do not establish every semantic failure.

### Worst output 1: `eru-03632`

- Generated: The is the the the the the the the
- Best-reference BLEU-1: 0.0000
- Repeated-token proportion: 88.89%

**Original Eru input:**
```json
{
  "act": "QUESTION",
  "category": "questions",
  "group_id": null,
  "id": "eru-03632",
  "reified": {
    "form": "single",
    "statements": [
      {
        "object": "?LOCATION",
        "predicate": "LOCATED_IN",
        "question": true,
        "subject": "HANA",
        "temporality": "FUTURE"
      }
    ]
  },
  "split": "test",
  "target": "ACT:\nQUESTION\n\nGRAPH:\n(HANA)-[:LOCATED_IN]->(?LOCATION)\n\nREIFIED:\nSUBJECT = HANA\nPREDICATE = LOCATED_IN\nOBJECT = ?LOCATION\nQUESTION = TRUE\nTEMPORALITY = FUTURE"
}
```

**Reference English variants:**
- Where will Hana be?
- Could you clarify Where will Hana be?
- Would you tell me: Where will Hana be?
- Please tell me where will Hana be.
- I would like to know where will Hana be.

### Worst output 2: `eru-04534`

- Generated: The is the the the the the the the
- Best-reference BLEU-1: 0.0000
- Repeated-token proportion: 88.89%

**Original Eru input:**
```json
{
  "act": "QUESTION",
  "category": "questions",
  "group_id": null,
  "id": "eru-04534",
  "reified": {
    "form": "single",
    "statements": [
      {
        "object": "PHYSICS",
        "predicate": "TEACH",
        "question": true,
        "subject": "?PERSON"
      }
    ]
  },
  "split": "test",
  "target": "ACT:\nQUESTION\n\nGRAPH:\n(?PERSON)-[:TEACH]->(PHYSICS)\n\nREIFIED:\nSUBJECT = ?PERSON\nPREDICATE = TEACH\nOBJECT = PHYSICS\nQUESTION = TRUE"
}
```

**Reference English variants:**
- Who teaches physics?
- Could you clarify Who teaches physics?
- Would you tell me: Who teaches physics?
- Please tell me who teaches physics.
- I would like to know who teaches physics.

### Worst output 3: `eru-05472`

- Generated: The is the the the the the the the
- Best-reference BLEU-1: 0.0000
- Repeated-token proportion: 88.89%

**Original Eru input:**
```json
{
  "act": "QUESTION",
  "category": "questions",
  "group_id": null,
  "id": "eru-05472",
  "reified": {
    "form": "single",
    "statements": [
      {
        "object": "?THING",
        "predicate": "OPEN",
        "question": true,
        "subject": "MARIA"
      }
    ]
  },
  "split": "test",
  "target": "ACT:\nQUESTION\n\nGRAPH:\n(MARIA)-[:OPEN]->(?THING)\n\nREIFIED:\nSUBJECT = MARIA\nPREDICATE = OPEN\nOBJECT = ?THING\nQUESTION = TRUE"
}
```

**Reference English variants:**
- What does Maria open?
- Could you clarify What does Maria open?
- Would you tell me: What does Maria open?
- Please tell me what does Maria open.
- I would like to know what does Maria open.

### Worst output 4: `eru-03070`

- Generated: The is the the the the the the
- Best-reference BLEU-1: 0.0000
- Repeated-token proportion: 87.50%

**Original Eru input:**
```json
{
  "act": "QUESTION",
  "category": "questions",
  "group_id": null,
  "id": "eru-03070",
  "reified": {
    "form": "single",
    "statements": [
      {
        "object": "?THING",
        "predicate": "PULL",
        "question": true,
        "subject": "YUSUF",
        "temporality": "PAST"
      }
    ]
  },
  "split": "test",
  "target": "ACT:\nQUESTION\n\nGRAPH:\n(YUSUF)-[:PULL]->(?THING)\n\nREIFIED:\nSUBJECT = YUSUF\nPREDICATE = PULL\nOBJECT = ?THING\nQUESTION = TRUE\nTEMPORALITY = PAST"
}
```

**Reference English variants:**
- What did Yusuf pull?
- Could you clarify What did Yusuf pull?
- Would you tell me: What did Yusuf pull?
- Please tell me what did Yusuf pull.
- I would like to know what did Yusuf pull.

### Worst output 5: `eru-03274`

- Generated: The is the the the the the the
- Best-reference BLEU-1: 0.0000
- Repeated-token proportion: 87.50%

**Original Eru input:**
```json
{
  "act": "QUESTION",
  "category": "questions",
  "group_id": null,
  "id": "eru-03274",
  "reified": {
    "form": "single",
    "statements": [
      {
        "object": "?THING",
        "predicate": "FIX",
        "question": true,
        "subject": "ZOE",
        "temporality": "PAST"
      }
    ]
  },
  "split": "test",
  "target": "ACT:\nQUESTION\n\nGRAPH:\n(ZOE)-[:FIX]->(?THING)\n\nREIFIED:\nSUBJECT = ZOE\nPREDICATE = FIX\nOBJECT = ?THING\nQUESTION = TRUE\nTEMPORALITY = PAST"
}
```

**Reference English variants:**
- What did Zoe fix?
- Could you clarify What did Zoe fix?
- Would you tell me: What did Zoe fix?
- Please tell me what did Zoe fix.
- I would like to know what did Zoe fix.

## Diagnostic interpretation

- The dominant observed failure is repetition and collapse toward generic tokens such as “The … the the …”.
- Held-out exact match is zero, so the checkpoint does not reproduce any reference variant.
- Exact-match and BLEU-1 are surface metrics and do not prove semantic preservation.
- Training and validation losses were recorded from one epoch only; they are not evidence that useful translation behavior has emerged.
- A full held-out evaluation plus model-improvement work would require substantially more training, but this report does not implement it.

