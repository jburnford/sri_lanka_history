# Sources and what may be published here

This repository is public. The rule, set on 16 November 2026: material that came from archive.org or a similar
open library may be published, including OCR text; material harvested from the History of Ceylon Tea website
(historyofceylontea.com) may not be published as raw OCR or page images.

| Material | Came from | In this repository |
|---|---|---|
| Ceylon Blue Books (63 volumes, 1863–1938) | archive.org; identifiers in `spine/bluebook/volumes.tsv`. Several are third-party re-uploads of JSTOR / South Asia Open Archives (CRL) scans (JSTOR cover pages in 1866–1877, 1896–1899, 1905, 1908, 1910, 1911); none of JSTOR's cover or footer text is in `tables/` | Parsed tables and page text (`spine/bluebook/tables`, `pages`) and everything extracted from them |
| Casie Chitty, *The Ceylon Gazetteer* (1834) | archive.org item `in.ernet.dli.2015.94788` | OCR text, parsed entries, indexed pages, and reviewed place matches with modern coordinates |
| *Tropical Agriculturist* | github.com/jburnford/tropical-agriculturist (public) | Derived tables only: name counts, grounding decisions. The corpus stays in its own repository |
| Colonial Office List graph | github.com/jburnford/col_matching | Read at build time; not copied here |
| Empire Evolution graph | github.com/Working-Papers-in-Critical-Search/paper-002-empire-evolution | Read at build time; not copied here |
| Wikidata | wikidata.org (CC0) | Items read back by identifier (`spine/gazetteer`) and search results (`spine/cache`) |
| GeoNames | geonames.org, Sri Lanka country extract (CC BY 4.0) | Selected reference coordinates and feature IDs for the 1834 Gazetteer layer |
| Catalogue of Life | ChecklistBank release 317005 (COL26.11, doi:10.48580/dgzy8, CC BY) | Name-match results (`spine/cache/col_match*.jsonl`) |
| Historical GIS (`geography/`) | Built in this project from the sources below; OpenStreetMap geometry (ODbL) for roads and railways | The GeoPackage, QGIS projects, scripts, input tables and review notes |
| 1936 Survey Department Motor Map; Ferguson's 1893 map | David Rumsey Map Collection, Stanford University Libraries (davidrumsey.com) | Georeferenced adaptations: the Motor Map scan, a JPEG-compressed copy of the Ferguson scan, and atlas tiles of both |
| Malaria report supplement 1934–35; Census of Ceylon 1911 | archive.org items `b32176910_0002` and `b28069365` (Wellcome Library scans) | The two PDFs (`geography/sources/`) and layers traced from the malaria maps |
| SRTM 30 m elevation | Tilezen terrain tiles, public AWS mirror | Atlas relief tiles only; `geography/historical-gis/fetch_elevation.sh` fetches the data |
| Ferguson’s *Ceylon Directory* (1922) | historyofceylontea.com | **No raw OCR or page images.** Structured listing and role facts only (`spine/directories/ferguson_1922/`, exported to `docs/data/people/`), citing the site’s quick-view pages |
| Ferguson’s *Ceylon Directory* and *Ceylon Handbook and Directory*, other years 1871–1947 (the pieces in `spine/kg_build/dirread/volumes.tsv` whose names begin with a year and a hyphen, and `FergusonsCeylonDirectory1920`) | historyofceylontea.com | **No raw OCR or page images.** Structured entries read from the pages (person, role, body, place; `spine/kg_build/dirread`, `spine/kg_build/people`) and tables built from them, on the same footing as the 1922 volume (decision of 30 November 2026) |
| Ceylon almanacs, calendars, handbooks and other directories, 1818–1922 (the remaining pieces in `spine/kg_build/dirread/volumes.tsv`) | archive.org and other open libraries, as recorded in `spine/sources/ocr_registry.tsv` | Structured entries and tables built from them (`spine/kg_build`). Raw page text is not included |
| K. M. de Silva, *A History of Sri Lanka* (1981) | archive.org item `bub_gb_dByI_qil26YC` | Extracted person records with summaries in our own words and page links (`spine/people/desilva_people.json`, exported to `docs/data/people/`) |
| Research assistant's person review | project staff | **Held back** (`spine/gold/`, `spine/grounding/people_review.jsonl`) until they agree to be named or the files are anonymised |

Before adding a new folder to `.gitignore`'s allow-list, add a row here saying where its contents came from.

## Blue Book second reading

`spine/sources/bluebook_ia_text/` holds the Internet Archive's own OCR text (search text and page index) for the
Blue Book items listed in `spine/bluebook/volumes.tsv`, fetched by `spine/bluebook/fetch_ia_text.py`. Source:
archive.org. It is used only to check the numbers in the parsed tables.

## Blue Book years not held

Checked 2026-11-17. No scan of these years was found on archive.org or HathiTrust. JSTOR South Asia Open Archives,
NYPL Digital Collections and the West Bengal Secretariat Library site could not be reached by script and are
unchecked. The National Archives, Kew, holds a complete run in series CO 59 ("Blue books of statistics"), one piece
per year, all open and none digitised. The volumes for 1821–1861 are reported to be handwritten (Sunday Observer,
15 October 2017; not confirmed).

| Missing year(s) | Kew reference |
|---|---|
| 1821–1862 | CO 59/30 to CO 59/73 (CO 59/41 and CO 59/45 are statistical tables 1826–1831 and the 1834 civil establishment) |
| 1864, 1865 | CO 59/75, CO 59/76 |
| 1867 | CO 59/78 |
| 1870 | CO 59/81 |
| 1872–1876 | CO 59/83 to CO 59/87 |
| 1878, 1879 | CO 59/89, CO 59/90 |
| 1884 | CO 59/95 |
| 1888 | CO 59/99 |
| 1895 | CO 59/106 |
| 1912 (main volume; only the supplementary is held) | CO 59/123 |
| 1939–1945 | CO 59/152, 153, 155 to 159 |

Other paper copies: the Sri Lanka National Archives reading room, Colombo (reported run 1821–1937), and the National
Museum Library, Colombo (reported 1864–1938).
