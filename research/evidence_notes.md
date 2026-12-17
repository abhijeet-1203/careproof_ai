# CareProof AI — Evidence Library Notes

Date: 2026-12-17. 22 sources in `evidence_library.json` (EV-01 to EV-22), all verified against a fetched page, official PDF, PubMed record, Crossref DOI record, or IEC webstore page.

## Sources that could NOT be verified and were dropped
- NABH dedicated "home healthcare" accreditation programme / standards: no such programme was found on nabh.co (programme list and "Explore NABH Standards" checked). NABH's Care Homes Accreditation Programme (1st Edition, September 2023) was verified and used instead.
- Old/incorrect ICMR URL `https://www.icmr.gov.in/icmrobject/custom_data/pdf/guidelines/ICMR_Ethical_Guidelines_2017.pdf` redirected to the ICMR homepage; replaced with the verified official link from ICMR's guidelines page (`.../resource-guidelines/ICMR_Ethical_Guidelines_2017.pdf`).
- `https://www.indiacode.nic.in/handle/123456789/20309` (India Code DPDP page) rendered empty in the browser fetcher; the official MeitY Gazette PDF of the Act was verified instead.
- WHO URLs that returned 404 or the wrong publication title and were dropped: `who.int/news-room/fact-sheets/detail/long-term-care` (404), `publications/i/item/9789241504174` (404), `publications/i/item/9241546182` (404), `publications/i/item/9789241548397` (resolved to a different WHO publication, not medical devices).
- Candidate peer-reviewed papers verified via PubMed/Crossref but omitted only because of the 22-source cap: Edgar 2024 Cochrane admission-avoidance hospital-at-home (10.1002/14651858.CD007491.pub3); Nilsson 2023 nursing-sensitive events in home healthcare (10.1016/j.ijnurstu.2022.104434); Stocker 2021 NEWS in care homes qualitative study (10.1136/bmjopen-2020-045469); Scott 2026 NEWS/NEWS2 systematic review (10.1186/s13643-026-03088-y); Chua 2022 hospital-at-home stakeholder meta-synthesis (10.1007/s11606-021-07065-0); Pesko 2018 home-health nurse–physician communication and readmission (10.1111/1475-6773.12667); Abusalem 2013 patient satisfaction in home health care (10.1111/j.1365-2702.2012.04211.x); Tate 2024 gerontological nursing competencies (10.1016/j.nedt.2023.106034); IEC 60601-1-11:2015+AMD1:2020 home healthcare environment standard (webstore.iec.ch/en/publication/67384).

## Caveats about included sources
- EV-02, EV-05, EV-13: WHO web pages; years are the page's published/last-updated dates read from WHO page metadata (11 Sep 2023; 19 May 2025; 2 Jul 2020).
- EV-03: NPSIF PDF from NHSRC; title page reads "National Patient Safety Implementation Framework (2018–2025) India", Ministry of Health & Family Welfare, Government of India.
- EV-06: NQAS guidebook is the 2nd Edition 2024 PDF (file path still contains a 2022 date string from its earlier upload).
- EV-09: abstract was read via PubMed; full text not fetched.
- EV-10: NEWS2 details read from the RCP resource page; the underlying 2017 RCP report PDF was not separately fetched.
- EV-15: IEC 62353 page is the official IEC webstore abstract; full standard is paywalled.
- EV-16: ICN policy brief PDF dated November 2026 was downloaded and read directly.
- The `web_search` tool was intermittently refused (DuckDuckGo bot check); fallback verification used direct page fetches, official PDFs, PubMed E-utilities and Crossref API. All DOIs in EV-07 to EV-12, EV-17 to EV-20 were confirmed via Crossref.
- For EV-11, EV-12 and EV-19 the publication issue year (from PubMed) is used where Crossref listed an earlier online-first year; EV-09 uses the 2024 issue year.
