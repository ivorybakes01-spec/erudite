# Third-party data notices

## Open English WordNet

The repository contains an Open English WordNet 2025 JSON export in
`english-wordnet-2025-json/`. Eru builds a derived SQLite lookup index from
that material; the source JSON is not modified. The upstream work is derived
from Princeton WordNet and licensed under Creative Commons Attribution 4.0
International, with attribution required to both Princeton WordNet and the
Open English WordNet team.

Attribution: **Open English WordNet, derived from Princeton WordNet.**

- [Open English WordNet downloads and license statement](https://en-word.net/downloads)
- [Open English WordNet license text](https://github.com/globalwordnet/english-wordnet/blob/main/LICENSE.md)
- [Creative Commons Attribution 4.0 International](https://creativecommons.org/licenses/by/4.0/)
- [Princeton WordNet license information](https://wordnet.princeton.edu/license-and-commercial-use)

The generated index is a local file, ignored by version control, and records
its source name, release, and license in its metadata. If distributing the
source corpus or a substantial portion of its contents, retain the required
upstream attribution and license notices.

## ConceptNet

The optional English commonsense index is built from ConceptNet 5.7.0
assertions and is licensed under Creative Commons Attribution-ShareAlike 4.0
International (CC BY-SA 4.0). ConceptNet includes contributions and imported
data from Commonsense Computing projects, Wikimedia projects, Games with a
Purpose, Princeton University's WordNet, DBPedia, Unicode, and OpenCyc.

Suggested attribution: **This work includes data from ConceptNet 5, compiled
by the Commonsense Computing Initiative, under CC BY-SA 4.0.**

- [Official assertion dump](https://s3.amazonaws.com/conceptnet/downloads/2019/edges/conceptnet-assertions-5.7.0.csv.gz)
- [ConceptNet data license and credits](https://github.com/commonsense/conceptnet5/blob/master/DATA-CREDITS.md)
- [ConceptNet license](https://github.com/commonsense/conceptnet5/blob/master/LICENSE.txt)
- [Creative Commons Attribution-ShareAlike 4.0](https://creativecommons.org/licenses/by-sa/4.0/)

The source dump and generated SQLite index are local, ignored data files. If
redistributing the database or another adaptation, preserve attribution and
comply with CC BY-SA 4.0, including its share-alike terms.
