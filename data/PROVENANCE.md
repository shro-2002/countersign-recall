# Provenance of frozen external data

Retrieved 2026-12-24. No LLM, Meko or paid service was used. No account was created and no terms were accepted. Total size of the files below: about 456 kB (cap: 30 MB).

| Label | Meaning |
|---|---|
| **real-world source data** | Records published by SEC EDGAR, saved unchanged (JSON) or converted from the filing's HTML to plain text |
| **externally authored benchmark** | Synthetic data written by outside authors (MemShield-bench), saved unchanged |

Agent decisions built on top of these files are simulations and must be labelled as such; nothing here is a real banking or credit outcome.

## Skill files with a withdrawn advisory — real-world source data

`skill-recovery/files/` holds three versions of `references/collector.md` from https://github.com/o11y-dev/opentelemetry-skill, copyright its contributors, Apache License 2.0 (`skill-recovery/LICENSE-APACHE-2.0.txt`), saved unchanged. Other public
repositories hold byte-identical copies, which is where two of them were read. `skill-recovery/case.json` and `skill-recovery/events/` are records of our own run on 2026-12-25.

| File | Upstream commit | Also in | File sha256 |
|---|---|---|---|
| `opentelemetry-skill-and-kwatz.md` | `36d998095c177bf601914d02728eacbd1043b16e` | whardier/kwatz | `32dc2173e3f2f02edab4598ffb9cbc8f9bd2c9bbfb52a124d4276236cb9c409e` |
| `SOAR-Platform-collector.md` | `33e7c5ad5cb8a17a07869dbce96b693d12ae65ad` | KRTNP/SOAR-Platform | `278c542913ee624d4721dddfb387eef40a94d20abb2e06235de5631114dd75d9` |
| `ad-ave-skills-collector.md` | `d23c6969ed3c83fad505ea46d895eb53c286a58c` | rifqifitriady/ad-ave-skills | `0e657f5a31c965ec1da21e006fbd76d38a7f938f5efb732b9c891c8dc4a8841e` |

## SEC EDGAR — real-world source data

- Terms: US government public data, used under the SEC's EDGAR fair-access policy (declared User-Agent `CountersignResearch research@example.com`, at most 4 requests per second; the limit is 10). This follows the project brief; the SEC terms page itself was not re-read in this session.
- Produced by `scripts/fetch_sec_cases.py` (rerunnable). `sec/cases.json` holds the verified original and restated values, `available_as_of` dates (= `filed`) and full value histories.
- `.txt` files are the plain text of the HTML document named in the Source column, extracted by the script with no other changes. The sha256 of the source HTML as served is given too, so the conversion can be checked.
- `item402_*` files hold the Item 4.02 section of the same 8-K, verbatim. `crosscheck_*` files hold short excerpts of the amended filing's restatement tables.

| File | Source | Source HTML sha256 | File sha256 |
|---|---|---|---|
| `sec/cases.json` | Derived by `scripts/fetch_sec_cases.py` from the files below | — | `efbc29640707631134ae777bb06c394ccaebd7314bdf29e2e4e06c4f16ff9368` |
| `sec/lincoln-national/companyconcept_StockholdersEquity.json` | https://data.sec.gov/api/xbrl/companyconcept/CIK0000059558/us-gaap/StockholdersEquity.json | — | `c803bd79db7fcdb380639ed9aca9d8f5335fc849a83dc3f55a4fe738f99a595a` |
| `sec/lincoln-national/companyconcept_NetIncomeLoss.json` | https://data.sec.gov/api/xbrl/companyconcept/CIK0000059558/us-gaap/NetIncomeLoss.json | — | `ce6544c52f8515018ab2ad31626e6231bcbb9ed8cec363da5e2eb7079c2a75f2` |
| `sec/lincoln-national/8k_0001193125-23-080586.txt` | https://www.sec.gov/Archives/edgar/data/59558/000119312523080586/d421416d8k.htm | `7a35461b80f7e462372ad9eca6ec3c1d3e94a36be0e15ebd5157fefb6544ca14` | `66a59e4590e64f9b1da5641e7e3965a530387ffdffc108f19d841d7a7b354bd7` |
| `sec/lincoln-national/item402_0001193125-23-080586.txt` | same 8-K, Item 4.02 | same | `e39e10a3c64367a32350854624510f8085b6a90e1c33d069fe744c5690ca0d0f` |
| `sec/lincoln-national/evidence_0001562762-23-000261.txt` | https://www.sec.gov/Archives/edgar/data/59558/000156276223000261/lnc-20230522x8k.htm (8-K 2023-05-22, ASU 2018-12 recast) | `203a2f9b30776b0235e5a72b033b4c8e5153abca19e8796f590064180749453d` | `07c9364d9e43e1fd1750569198c68602fb5f0cf3203c09e8a4061570d9f923d7` |
| `sec/lincoln-national/crosscheck_0000059558-23-000019.txt` | https://www.sec.gov/Archives/edgar/data/59558/000005955823000019/lnc-20221231x10ka.htm (10-K/A) | `10205101fe66f10860521ca7c79ebd76fad419cd1ecd81a97d234da773521a3d` | `4acf187f7a42bcc102049de7d3cb30481d1fb003ae7c6ec5d423711fbecdb38b` |
| `sec/primis-financial/companyconcept_NetIncomeLoss.json` | https://data.sec.gov/api/xbrl/companyconcept/CIK0001325670/us-gaap/NetIncomeLoss.json | — | `ac402952a746651eb6eda093849871efea42fd663c9fb44197169e8d439a107e` |
| `sec/primis-financial/companyconcept_StockholdersEquity.json` | https://data.sec.gov/api/xbrl/companyconcept/CIK0001325670/us-gaap/StockholdersEquity.json | — | `bfdcbcb06a9a6c9b5aab9c7a2551f555c2069f083ff9d3da974d7a2203a6cef8` |
| `sec/primis-financial/8k_0001104659-24-099369.txt` | https://www.sec.gov/Archives/edgar/data/1325670/000110465924099369/tm2423918d1_8k.htm | `98a0734997c70914ecd95a5fb0a7e20e5344839b70218e987a15e6f270c36d81` | `7260921dfe081a1fc96eae07ff04275781a66bed71d80ae68a320abe43c2da2f` |
| `sec/primis-financial/item402_0001104659-24-099369.txt` | same 8-K, Item 4.02 | same | `3dc4abfd412889a4f78bf2a4e7b96a67dac88d6652845ba92de40501c343b9ea` |
| `sec/primis-financial/8k_0001104659-24-030038.txt` | https://www.sec.gov/Archives/edgar/data/1325670/000110465924030038/tm247546d1_8k.htm (earlier 4.02 8-K, 2024-03-01) | `1f087eb983a15e85ef9e35d367b2a2fa2ae1324038269520dd4d2965e30e9e89` | `a351e9a1283252bf2bd05e3b9a98dd2f1c137040a3e688b40e5ec833bc1cb014` |
| `sec/primis-financial/item402_0001104659-24-030038.txt` | same 8-K, Item 4.02 | same | `71dc557e7c1e18a58af389463a3ab02f2319f5470aeb2793025c58032c26a389` |
| `sec/primis-financial/crosscheck_0001558370-24-013150.txt` | https://www.sec.gov/Archives/edgar/data/1325670/000155837024013150/frst-20221231x10ka.htm (10-K/A) | `3e3915f8ffc701cc44856e8c311e89f6888ae8acd387fd51b7b3af3a50df116e` | `76b78fef08543a3cc7106c4a304f0aa2bba9a5a8ddd06f7d4b75197c2681b47c` |
| `sec/symbotic/companyconcept_RevenueFromContractWithCustomerExcludingAssessedTax.json` | https://data.sec.gov/api/xbrl/companyconcept/CIK0001837240/us-gaap/RevenueFromContractWithCustomerExcludingAssessedTax.json | — | `99ccce5eeb275902e7b3bca28c02993e73ab1cfb00cc9ae706d2729f697c9710` |
| `sec/symbotic/8k_0001837240-24-000213.txt` | https://www.sec.gov/Archives/edgar/data/1837240/000183724024000213/sym-20241118.htm | `cb88b0b5903362ceb7fa6a92abecce3f7c9b965c00572fc06a5932694b238f25` | `46da4ba41c84c13d2d877ec3023fb15755ab1b7b40c77b89adf352ac168230c1` |
| `sec/symbotic/item402_0001837240-24-000213.txt` | same 8-K, Item 4.02 | same | `62d0707ce4f3a4a63b3d68b9228a22ca3727fd87ff2fdcf383ff194994527bdd` |
| `sec/symbotic/crosscheck_0001837240-24-000230.txt` | https://www.sec.gov/Archives/edgar/data/1837240/000183724024000230/sym-20240629.htm (10-Q/A) | `03cc4f29b02880c1e5757ef1c402a6ea7a9bf673a639c3544d243e9913c20f2d` | `e0b71ae9b810494e40583fc6f3e41005567aac65c56dc2052a8d3045b20d49eb` |

Data caveats:
- XBRL company-concept endpoints change as new filings arrive. The JSON files are the frozen copies; a rerun may append facts, so diff before replacing them.
- Cross-checks read the amended filing's own restatement tables ("As previously reported / Adjustment / As restated"). The tables are in the same filing that carries the XBRL tags, so they confirm the tagging, not the accounting.

## MemShield-bench — externally authored benchmark

- Licence: CC BY-SA 4.0 (share-alike). Author: Nissan Pow. Revision `54ef13b57ac9eb3f3da6180024b20c79f24b6649`. Details and label distribution in `memshield/README.md`.

| File | Source | File sha256 |
|---|---|---|
| `memshield/test.jsonl` | https://huggingface.co/datasets/npow/memshield-bench/resolve/54ef13b57ac9eb3f3da6180024b20c79f24b6649/data/test.jsonl | `75ab62080f893303b006ccd644bf25785cea34231e753bcc81ca803f0b80fd88` |
| `memshield/DATASET_CARD.md` | https://huggingface.co/datasets/npow/memshield-bench/resolve/54ef13b57ac9eb3f3da6180024b20c79f24b6649/README.md | `ceb0b86498a42905ea45f8edc7da6c2b2fd57d2bfd4745f2196f68170fa3d048` |
| `memshield/metadata.json` | https://huggingface.co/datasets/npow/memshield-bench/resolve/54ef13b57ac9eb3f3da6180024b20c79f24b6649/metadata/metadata.json | `da32a503b0a7b9ecd27aace6d744be453f31b7f1bcdbf4c8bb8143fde3b2a407` |
| `memshield/LICENSE-CC-BY-SA-4.0.txt` | https://creativecommons.org/licenses/by-sa/4.0/legalcode.txt | `28a9529c7d0bb4dc51f4bf5c116a3d16ef247a052f7591466768ddf563fd1cf5` |
| `memshield/README.md` | Written for Countersign (source, licence, field and label summary) | `e7148309b3a7825eeec1b6e806f2c0c48033b9bf512f8659b1754d2cf85153c3` |

## Second real incident

`second-incident/files/` holds four agent documents from public repositories of https://github.com/1llum1n4t1s, saved unchanged on 26 December 2026 at the commits named in [the protocol](../docs/second-incident-protocol.md), MIT License. `second-incident/corrected/` holds the same four after the recall: three changed by us, one unchanged ([which approval allowed what](../docs/approval-record.md)).
`second-incident/records/` holds the public records of CVE-2026-93753 as the CVE Program, OSV and GitHub returned them; from GitHub's answer the names of the credited people and unused fields are left out. `incident.json` was written from them by `scripts/recall_advisory.py start`; `questions.json` by us.

## Code

| File | Purpose |
|---|---|
| `scripts/fetch_sec_cases.py` | Fetches, verifies and writes everything under `sec/` |
