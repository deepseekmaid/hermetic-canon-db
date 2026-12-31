"""初始化公开域文献注册表、阿格里帕 7 阶幻方与 28 月宿（优先自动加载已核校的 28 宿全量文件，缺省回退至 1-5 宿种子）。"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HEBREW_STANDARD = {"א": 1, "ב": 2, "ג": 3, "ד": 4, "ה": 5, "ו": 6, "ז": 7, "ח": 8, "ט": 9, "י": 10, "כ": 20, "ל": 30, "מ": 40, "נ": 50, "ס": 60, "ע": 70, "פ": 80, "צ": 90, "ק": 100, "ר": 200, "ש": 300, "ת": 400, "ך": 20, "ם": 40, "ן": 50, "ף": 80, "ץ": 90}
HEBREW_GADOL = {**HEBREW_STANDARD, "ך": 500, "ם": 600, "ן": 700, "ף": 800, "ץ": 900}

def build_agrippa_odd_kamea(n: int):
    grid, r, c = [[0] * n for _ in range(n)], n // 2 + 1, n // 2
    for num in range(1, n * n + 1):
        grid[r][c] = num
        nr, nc = (r + 1) % n, (c + 1) % n
        if grid[nr][nc] != 0: r = (r + 2) % n
        else: r, c = nr, nc
    return grid

def compute_hebrew_gematria(text: str, mode: str = "standard") -> int:
    table = HEBREW_GADOL if mode == "gadol" else HEBREW_STANDARD
    return sum(table[ch] for ch in text if ch != " ")

def compute_kamea_path(text: str, order: int, mode: str = "standard") -> list[int]:
    table, max_cell, path = (HEBREW_GADOL if mode == "gadol" else HEBREW_STANDARD), order * order, []
    for ch in text:
        if ch == " ": continue
        v = table[ch]
        while v > max_cell and v % 10 == 0: v //= 10
        while v > max_cell: v = sum(int(d) for d in str(v))
        path.append(v)
    return path

def build_witnesses():
    return [
        {"witness_id": "eebo_agrippa_1651_a26565", "work_title": "Three Books of Occult Philosophy (De Occulta Philosophia)", "author": "Heinrich Cornelius Agrippa von Nettesheim", "translator_or_scribe": "John French (J.F.)", "date_composed": 1533, "date_witness": 1651, "language": "en-EarlyModern", "archive": "EEBO-TCP Phase I (Oxford Text Archive)", "identifier": "A26565", "license": "CC0-1.0", "url": "https://en.wikisource.org/wiki/Three_Books_of_Occult_Philosophy"},
        {"witness_id": "openscriptures_morphhb_wlc", "work_title": "Westminster Leningrad Codex (OpenScriptures Hebrew Bible)", "author": "OpenScriptures Contributors / Westminster Hebrew Institute", "date_witness": 1008, "language": "hbo", "archive": "GitHub openscriptures/morphhb", "identifier": "wlc-osis-v4.20", "license": "CC-BY-4.0", "attribution_notice": "Hebrew Bible text from OpenScriptures morphhb (CC BY 4.0); underlying WLC text is Public Domain.", "url": "https://github.com/openscriptures/morphhb"},
        {"witness_id": "ms_krakow_bj793_picatrix", "work_title": "Picatrix (Latin translation of Ghayat al-Hakim)", "author": "Pseudo-Majriti (Maslama al-Qurtubi)", "date_composed": 1050, "date_witness": 1458, "language": "la", "archive": "Jagiellonian Library (Biblioteka Jagiellonska)", "identifier": "MS BJ 793", "license": "PD", "url": "https://jbc.bj.uj.edu.pl/"},
        {"witness_id": "zoega_1910_old_icelandic", "work_title": "A Concise Dictionary of Old Icelandic", "author": "Geir T. Zoega", "date_composed": 1910, "date_witness": 1910, "language": "non", "archive": "GitHub stscoundrel/old-icelandic-zoega", "identifier": "zoega-1910-json", "license": "MIT", "attribution_notice": "Structured JSON derived from stscoundrel/old-icelandic-zoega (MIT); original 1910 dictionary is Public Domain.", "url": "https://github.com/stscoundrel/old-icelandic-zoega"},
        {"witness_id": "dickins_1915_rune_poems", "work_title": "Runic and Heroic Poems of the Old Teutonic Peoples", "author": "Bruce Dickins", "date_composed": 1915, "date_witness": 1915, "language": "non/ang/en", "archive": "Internet Archive (Cambridge University Press, 1915)", "identifier": "runicheroicpoems00dick", "license": "PD", "url": "https://archive.org/details/runicheroicpoems00dick"},
        {"witness_id": "rundata_uppsala_odbl", "work_title": "Derived Old Norse Runic Inscriptions Corpus (based on Scandinavian Runic-text Database, Uppsala University)", "author": "Uppsala Runic Forum, Department of Scandinavian Languages, Uppsala University", "date_composed": 2014, "date_witness": 2014, "language": "non/en", "archive": "Uppsala University (ODbL-1.0)", "identifier": "srd2014", "license": "ODbL-1.0", "attribution_notice": "Derived table old_norse_runic_inscriptions is based on data from Uppsala University (http://www.nordiska.uu.se/forskn/samnord.htm) under ODbL-1.0 / DbCL. Per ODbL-1.0 terms, this derived database is NOT named Samnordisk runtextdatabas or Scandinavian Runic-text Database.", "url": "http://www.nordiska.uu.se/forskn/samnord.htm"},
        {"witness_id": "sefer_yetzirah_pd_hebrew", "work_title": "Sefer Yetzirah (Short, Long & Gra Recensions, Hebrew Public Domain Text)", "author": "Anonymous (Classical Hebrew Cosmological Treatise)", "date_composed": 300, "date_witness": 1562, "language": "he", "archive": "Mantua 1562 / Warsaw 1884 Public Domain Editions (Sefaria/Wikisource PD)", "identifier": "SY-Mantua-1562-Warsaw-1884", "license": "PD", "url": "https://he.wikisource.org/wiki/%D7%A1%D7%A4%D7%A8_%D7%99%D7%A6%D7%99%D7%A8%D7%94"},
        {"witness_id": "westcott_1887_sefer_yetzirah", "work_title": "Sepher Yetzirah, The Book of Formation", "author": "Anonymous (trans. William Wynn Westcott, 1887)", "translator_or_scribe": "William Wynn Westcott", "date_composed": 300, "date_witness": 1887, "language": "en", "archive": "London 1887 / Sacred-Texts Public Domain", "identifier": "Westcott-1887-SY", "license": "PD", "attribution_notice": "1887 Public Domain English translation by William Wynn Westcott; classical Hebrew treatise traditionally attributed to Patriarch Abraham.", "url": "https://en.wikisource.org/wiki/Sepher_Yetzirah_(Westcott)"},
        {"witness_id": "kalisch_1877_sepher_yezirah", "work_title": "Sepher Yezirah: A Book on Creation; or, The Jewish Metaphysics of Remote Antiquity", "author": "Anonymous (ed. & trans. Isidor Kalisch)", "translator_or_scribe": "Rev. Dr. Isidor Kalisch", "date_composed": 300, "date_witness": 1877, "language": "he/en", "archive": "New York: L. H. Frank & Co. (1877 Public Domain Bilingual Edition)", "identifier": "Kalisch-1877-SY", "license": "PD", "attribution_notice": "1877 Public Domain Hebrew-English Short Recension edition by Rev. Dr. Isidor Kalisch.", "url": "https://archive.org/details/1877-kalisch-sepher-yezirah"},
        {"witness_id": "kircher_1652_oedipus_aegyptiacus", "work_title": "Oedipus Aegyptiacus, Tomus II, Classis IV: Cabala Hebraeorum", "author": "Athanasius Kircher", "date_composed": 1652, "date_witness": 1653, "language": "la/he", "archive": "Rome: Vitalis Mascardi (1652-1653 Public Domain Folio)", "identifier": "Kircher-1652-Oedipus-T2-C4", "license": "PD", "attribution_notice": "Public Domain 1652-1653 Roman edition of Athanasius Kircher's Oedipus Aegyptiacus (Tomus II, Classis IV, Cabala Hebraeorum Arbor Sephirothica).", "url": "https://archive.org/details/athanasii-kircheri-oedipus-aegyptiacus"},
        {"witness_id": "eebo_pseudo_agrippa_1655_a26563", "work_title": "Henry Cornelius Agrippa, His Fourth Book of Occult Philosophy (Of Geomancy; Gerard of Cremona, Of Astronomical Geomancy — Pseudo-Agrippa spurious attribution)", "author": "Pseudo-Agrippa / Gerard of Cremona (spurious attribution to H. C. Agrippa)", "translator_or_scribe": "Robert Turner", "date_composed": 1565, "date_witness": 1655, "language": "en-EarlyModern", "archive": "EEBO-TCP Phase I (Oxford Text Archive)", "identifier": "A26563", "license": "CC0-1.0", "attribution_notice": "Historically spurious Pseudo-Agrippa work (distinct from authentic 1533 De Occulta Philosophia A26565); includes Gerard of Cremona's Astronomical Geomancy.", "url": "https://quod.lib.umich.edu/e/eebo/A26563.0001.001"},
        {"witness_id": "cattan_1591_geomancie", "work_title": "The Geomancie of Maister Christopher Cattan Gentleman", "author": "Christopher Cattan", "translator_or_scribe": "Francis Sparry", "date_composed": 1558, "date_witness": 1591, "language": "en-EarlyModern", "archive": "London 1591 (John Wolfe) Public Domain", "identifier": "STC-4864", "license": "PD", "url": "https://archive.org/details/bim_early-english-books-1475-1640_the-geomancie-of-maister_cattan-christophe-de_1591"},
        {"witness_id": "ruland_1612_lexicon_alchemiae", "work_title": "Lexicon Alchemiae sive Dictionarium Alchemisticum", "author": "Martin Ruland the Younger", "date_composed": 1612, "date_witness": 1612, "language": "la/de", "archive": "sarahalang/alchemical-dictionaries (Zenodo 14638445; Frankfurt 1612 Palthenius)", "identifier": "zenodo-14638445-ruland-1612", "license": "CC-BY-4.0", "attribution_notice": "TEI-XML derived from Sarah Lang et al., Two Alchemical Dictionaries in TEI-XML (sarahalang/alchemical-dictionaries, Zenodo 10.5281/zenodo.14638445, CC-BY-4.0); original 1612 printed lexicon is Public Domain.", "url": "https://doi.org/10.5281/zenodo.14638445"},
        {"witness_id": "sommerhoff_1701_lexicon_chymicum", "work_title": "Lexicon Pharmaceutico-Chymicum Latino-Germanicum et Germanico-Latinum", "author": "Johann Christoph Sommerhoff", "date_composed": 1701, "date_witness": 1701, "language": "la/de", "archive": "sarahalang/alchemical-dictionaries (Zenodo 14638445; Nuremberg 1701/1702 Zieger)", "identifier": "zenodo-14638445-sommerhoff-1701", "license": "CC-BY-4.0", "attribution_notice": "TEI-XML derived from Sarah Lang et al. / Mayer 2022, Two Alchemical Dictionaries in TEI-XML (sarahalang/alchemical-dictionaries, Zenodo 10.5281/zenodo.14638445, CC-BY-4.0); original 1701 printed lexicon is Public Domain.", "url": "https://doi.org/10.5281/zenodo.14638445"},
        {"witness_id": "ripley_1591_compound_alchymy", "work_title": "The Compound of Alchymy; or, The Ancient Hidden Art of Archemie (Twelve Gates)", "author": "George Ripley", "date_composed": 1471, "date_witness": 1591, "language": "en-EarlyModern", "archive": "London 1591 (Thomas Orwin, ed. Ralph Rabbards) Public Domain", "identifier": "STC-21057", "license": "PD", "attribution_notice": "Public Domain 1591 London edition of George Ripley's 1471 Compound of Alchymy (Twelve Gates).", "url": "https://archive.org/details/compoundofalchym00ripl"},
        {"witness_id": "emlap_zcu_100_prints", "work_title": "EMLAP: Early Modern Latin Alchemical Prints Metadata Catalog (100 Prints)", "author": "Georgiana Hedesan, Vojtech Kase, and CCS-ZCU EMLAP Contributors", "date_composed": 2025, "date_witness": 2025, "language": "la/en", "archive": "CCS-ZCU/EMLAP_ETL (Zenodo 14765294)", "identifier": "zenodo-14765294-emlap-catalog", "license": "CC-BY-SA-4.0", "attribution_notice": "Isolated strictly to single table alchemy_emlap_catalog under CC-BY-SA-4.0 from CCS-ZCU/EMLAP_ETL (Zenodo 10.5281/zenodo.14765294). No other table in canon.sqlite derives from this witness.", "url": "https://doi.org/10.5281/zenodo.14765294"},
        {"witness_id": "idp_dclp_pgm_epidoc", "work_title": "Integrating Digital Papyrology (papyri.info / Duke DC3 & DCLP EpiDoc XML Editions of Greek Magical Papyri)", "author": "Duke Collaboratory for Classics Computing (DC3) & Digital Corpus of Literary Papyri (DCLP) Contributors", "date_composed": 300, "date_witness": 2024, "language": "grc/cop", "archive": "GitHub papyri/idp.data (papyri.info DCLP EpiDoc XML)", "identifier": "idp-dclp-pgm-epidoc", "license": "CC-BY-3.0", "attribution_notice": "Greek and Coptic papyrus transcriptions derived from Integrating Digital Papyrology (papyri.info / papyri/idp.data DCLP EpiDoc XML) under Creative Commons Attribution 3.0 (CC-BY-3.0). Zero modern copyrighted English translations (no Betz 1986) are included.", "url": "https://github.com/papyri/idp.data"},
        {"witness_id": "kenyon_1893_british_museum_papyri", "work_title": "Greek Papyri in the British Museum: Catalogue, with Texts, Vol. I (P.Lond. I 46, 47, 121, 122)", "author": "Frederic G. Kenyon (ed., British Museum Dept. of Manuscripts)", "date_composed": 300, "date_witness": 1893, "language": "grc/en", "archive": "British Museum, London (1893 Public Domain Editio Princeps)", "identifier": "P.Lond.I.1893", "license": "PD", "attribution_notice": "1893 Public Domain British Museum edition of London Magical Papyri (including P.Lond. I 46 = PGM V, P.Lond. I 121 = PGM VII, P.Lond. I 122 = PGM VIII), supplemented by 19th-c. Public Domain editions (Parthey 1865, Leemans 1885, Wessely 1888).", "url": "https://archive.org/details/greekpapyriinbri01brit"},
        {"witness_id": "first1kgreek_homer_tlg0012", "work_title": "Homeri Opera: Iliad (tlg0012.tlg001) & Odyssey (tlg0012.tlg002) Greek Critical Text", "author": "Homer (ed. David B. Monro & Thomas W. Allen, Oxford Classical Texts / OpenGreekAndLatin First1KGreek)", "date_composed": -750, "date_witness": 1920, "language": "grc", "archive": "OpenGreekAndLatin / First1KGreek & Monro-Allen Oxford Classical Texts (tlg0012.tlg001 / tlg0012.tlg002)", "identifier": "tlg0012.tlg001-tlg002", "license": "CC-BY-4.0", "attribution_notice": "Ancient Greek hexameter text of Homer's Iliad (tlg0012.tlg001) and Odyssey (tlg0012.tlg002) collated against OpenGreekAndLatin / First1KGreek (CC-BY-4.0) and Monro & Allen's 1902-1920 Public Domain Oxford Classical Texts edition for Homeromanteion verification.", "url": "https://github.com/OpenGreekAndLatin/First1KGreek"},
        {"witness_id": "butler_1898_1900_homer_pd", "work_title": "The Iliad of Homer (1898) & The Odyssey of Homer (1900), Rendered into English Prose", "author": "Homer", "translator_or_scribe": "Samuel Butler", "date_composed": -750, "date_witness": 1900, "language": "en", "archive": "London (Longmans, Green, and Co., 1898/1900) / Project Gutenberg Public Domain (#2199 & #1727)", "identifier": "Butler-Homer-1898-1900", "license": "PD", "attribution_notice": "Public Domain English translations by Samuel Butler (The Iliad of Homer, 1898; The Odyssey of Homer, 1900). Zero modern copyrighted translations are used.", "url": "https://www.gutenberg.org/ebooks/2199"},
        {"witness_id": "coptic_scriptorium_kyprianos", "work_title": "Kyprianos Database of Ancient Ritual Texts and Objects & CopticScriptorium Magical Papyri", "author": "University of Würzburg Coptic Magical Papyri Project (ed. Korshi Dosoo, Markéta Preininger et al.) & CopticScriptorium Contributors", "date_composed": 500, "date_witness": 2026, "language": "cop/en", "archive": "Julius-Maximilians-Universität Würzburg Kyprianos (ODbL-1.0/DbCL-1.0) & GitHub CopticScriptorium/corpora (CC-BY-4.0)", "identifier": "kyprianos-2026-07-coptic-scriptorium", "license": "ODbL-1.0", "attribution_notice": "Isolated strictly to single table pgm_coptic_magical_texts under ODbL-1.0 / DbCL-1.0 (Würzburg Kyprianos Database, https://www.coptic-magic.phil.uni-wuerzburg.de/) and CC-BY-4.0 (CopticScriptorium magical-papyri). Zero NC files included; no other table in canon.sqlite derives from this witness.", "url": "https://www.coptic-magic.phil.uni-wuerzburg.de/"},
        {"witness_id": "agrippa_1533_cologne_latin", "work_title": "De Occulta Philosophia Libri Tres (1533 Cologne Complete Folio Edition)", "author": "Heinrich Cornelius Agrippa von Nettesheim", "date_composed": 1533, "date_witness": 1533, "language": "la", "archive": "Cologne: Johannes Soter (1533 Public Domain Editio Completa; Library of Congress / Latin Wikisource)", "identifier": "Agrippa-1533-Cologne-Soter", "license": "PD", "attribution_notice": "1533 Public Domain Cologne edition of Henricus Cornelius Agrippa's De Occulta Philosophia Libri Tres (Johannes Soter, July 1533).", "url": "https://archive.org/details/DeOccultaPhilosophiaLoc1533"},
        {"witness_id": "hermes_de_xv_stellis_latin_1508", "work_title": "Liber Hermetis de Quindecim Stellis, Quindecim Lapidibus, Quindecim Herbis et Quindecim Imaginibus (Quadripartitum Hermetis)", "author": "Pseudo-Hermes Trismegistus (Medieval Latin Tradition)", "date_composed": 1250, "date_witness": 1508, "language": "la", "archive": "Venice 1508 Liechtenstein / 13th-15th c. Latin Manuscript Tradition (Public Domain)", "identifier": "Hermes-De-XV-Stellis-1508", "license": "PD", "attribution_notice": "Public Domain medieval and Renaissance Latin Liber Hermetis de Quindecim Stellis / Quadripartitum Hermetis tradition (13th-15th c. MSS & Venice 1508 printed witness).", "url": "https://archive.org/details/liberquadriparti00ptol"},
        {"witness_id": "maier_1618_atalanta_fugiens", "work_title": "Atalanta Fugiens, hoc est, Emblemata Nova de Secretis Naturae Chymica", "author": "Michael Maier (copperplates by Matthaeus Merian the Elder)", "date_composed": 1617, "date_witness": 1618, "language": "la/de", "archive": "Oppenheim: Johann Theodor de Bry (1618 Public Domain Mark 1.0; Science History Institute / Getty Research Institute)", "identifier": "atalantafugiensh00maie-1618", "license": "PDM", "attribution_notice": "1618 Oppenheim edition of Michael Maier's Atalanta Fugiens (engraved by Matthaeus Merian, printed by Johann Theodor de Bry; Public Domain Mark 1.0). Zero modern copyrighted translations or Brown University Furnace and Fugue CC BY-NC-ND 4.0 essays/recordings are included.", "url": "https://archive.org/details/atalantafugiensh00maie"},
        {"witness_id": "gessmann_1906_geheimsymbole", "work_title": "Die Geheimsymbole der Chemie und Medicin des Mittelalters", "author": "Gustav Wilhelm Gessmann", "date_composed": 1899, "date_witness": 1906, "language": "de/la", "archive": "Munich: Verlag der Freien Literatur / Graz 1899-1906 (Public Domain)", "identifier": "diegeheimsymbol00gessgoog", "license": "PD", "attribution_notice": "Public Domain 1899/1906 German-Latin lexicon of medieval alchemical and medical Decknamen and symbols by G. W. Gessmann.", "url": "https://archive.org/details/diegeheimsymbol00gessgoog"},
    ]

def build_agrippa_kameas():
    matrices = {
        "saturn": build_agrippa_odd_kamea(3), "jupiter": [[4, 14, 15, 1], [9, 7, 6, 12], [5, 11, 10, 8], [16, 2, 3, 13]],
        "mars": build_agrippa_odd_kamea(5), "sun": [[6, 32, 3, 34, 35, 1], [7, 11, 27, 28, 8, 30], [19, 14, 16, 15, 23, 24], [18, 20, 22, 21, 17, 13], [25, 29, 10, 9, 26, 12], [36, 5, 33, 4, 2, 31]],
        "venus": build_agrippa_odd_kamea(7), "mercury": [[8, 58, 59, 5, 4, 62, 63, 1], [49, 15, 14, 52, 53, 11, 10, 56], [41, 23, 22, 44, 45, 19, 18, 48], [32, 34, 35, 29, 28, 38, 39, 25], [40, 26, 27, 37, 36, 30, 31, 33], [17, 47, 46, 20, 21, 43, 42, 24], [9, 55, 54, 12, 13, 51, 50, 16], [64, 2, 3, 61, 60, 6, 7, 57]],
        "moon": build_agrippa_odd_kamea(9),
    }
    names_spec = {
        "saturn": [("intelligence", "Agiel", "אגיאל", "standard"), ("spirit", "Zazel", "זאזל", "standard")],
        "jupiter": [("intelligence", "Iophiel", "יהפיאל", "standard"), ("spirit", "Hismael", "הסמאל", "standard")],
        "mars": [("intelligence", "Graphiel", "גראפיאל", "standard"), ("spirit", "Bartzabel", "ברצבאל", "standard")],
        "sun": [("intelligence", "Nakhiel", "נכיאל", "standard"), ("spirit", "Sorath", "סורת", "standard")],
        "venus": [("intelligence", "Hagiel", "הגיאל", "standard"), ("spirit", "Kedemel", "קדמאל", "standard")],
        "mercury": [("intelligence", "Tiriel", "טיריאל", "standard"), ("spirit", "Taphthartharath", "תפתרתרת", "standard")],
        "moon": [("spirit", "Chasmodai", "חשמודאי", "standard"), ("spirit", "Shedbarshemoth Shartathan", "שדברשהמעת שרתתן", "gadol")],
    }
    correspondences_spec = {
        "saturn": ("lead", "saturday", ["domicile_capricorn", "domicile_aquarius", "exaltation_libra"]),
        "jupiter": ("tin", "thursday", ["domicile_sagittarius", "domicile_pisces", "exaltation_cancer"]),
        "mars": ("iron", "tuesday", ["domicile_aries", "domicile_scorpio", "exaltation_capricorn"]),
        "sun": ("gold", "sunday", ["domicile_leo", "exaltation_aries"]),
        "venus": ("copper", "friday", ["domicile_taurus", "domicile_libra", "exaltation_pisces"]),
        "mercury": ("quicksilver", "wednesday", ["domicile_gemini", "domicile_virgo", "exaltation_virgo"]),
        "moon": ("silver", "monday", ["domicile_cancer", "exaltation_taurus"]),
    }
    result = []
    for planet, mat in matrices.items():
        n = len(mat); magic_const = n * (n * n + 1) // 2; metal, day, dignities = correspondences_spec[planet]
        canonical_names = [{"role": role, "transliteration": translit, "hebrew_consonants": heb, "gematria_mode": g_mode, "gematria_value": compute_hebrew_gematria(heb, g_mode), "kamea_path_numbers": compute_kamea_path(heb, n, g_mode), "witness_id": "eebo_agrippa_1651_a26565", "locator": "Book II, Ch. XXII"} for role, translit, heb, g_mode in names_spec[planet]]
        result.append({"entity_id": f"agrippa:kamea:{planet}", "tradition_id": "agrippa_1533", "planet": planet, "order": n, "magic_constant": magic_const, "sum_total": magic_const * n, "matrix": mat, "canonical_names": canonical_names, "correspondences": {"metal": metal, "day": day, "prefer_dignities": dignities, "forbid_conditions": ["retrograde", "combust", "moon_void_of_course"]}, "witness_id": "eebo_agrippa_1651_a26565", "locator": "Book II, Ch. XXII"})
    return result

def build_lunar_mansions(existing_by_idx=None, force_seed_only: bool = False):
    mansions_meta = [
        ("Al-Sharatain", "Alnath", ["journeys", "discord"], ["marriage"]), ("Al-Butain", "Albotayn", ["finding_treasures", "retaining_captives"], ["voyages"]),
        ("Al-Thurayya", "Athoraia", ["safe_navigation", "alchemy", "hunting"], ["marriage"]), ("Al-Dabaran", "Aldebaran", ["destruction_of_buildings", "discord"], ["construction"]),
        ("Al-Haq'ah", "Alchatay", ["learning", "health", "goodwill"], ["enmity"]), ("Al-Han'ah", "Alhanna", ["hunting", "besieging_towns"], ["harvest"]),
        ("Al-Dhira", "Aldira", ["gain", "merchandise", "favor_of_rulers"], ["conflict"]), ("Al-Nathrah", "Alnathra", ["love", "friendship", "safe_travel"], ["captivity"]),
        ("Al-Tarf", "Atarf", ["hindering_harvests", "discord"], ["travel"]), ("Al-Jabhah", "Algebha", ["healing", "building_strength", "love"], ["imprisonment"]),
        ("Al-Zubrah", "Azobra", ["trade", "liberation_of_captives"], ["treachery"]), ("Al-Sarfah", "Azarfa", ["prosperity_of_harvests", "improvement_of_servants"], ["navigation"]),
        ("Al-Awwa", "Alhaire", ["benevolence", "gain", "freedom_of_captives"], ["hostility"]), ("Al-Simak", "Azimech", ["healing_sick", "safe_voyage", "reconciliation"], ["quarrel"]),
        ("Al-Ghafr", "Algrapha", ["digging_wells", "finding_treasures", "friendship"], ["travel"]), ("Al-Zubana", "Azubene", ["hindering_merchandise", "separation"], ["marriage", "trade"]),
        ("Al-Iklil", "Alichil", ["fortifying_buildings", "love", "safety_from_thieves"], ["voyages"]), ("Al-Qalb", "Alcalb", ["conspiracy", "defense_against_enemies"], ["harmony"]),
        ("Al-Shaulah", "Exaula", ["besieging_cities", "destroying_seamen"], ["merchandise"]), ("Al-Na'am", "Nahaym", ["taming_beasts", "strengthening_prisons"], ["flight"]),
        ("Al-Baldah", "Elbelda", ["harvests", "gain", "building_stability"], ["marriage"]), ("Sa'd al-Dhabih", "Caadaldeba", ["healing_sick", "escape_of_captives"], ["stagnation"]),
        ("Sa'd Bula", "Caadebula", ["healing_diseases", "dissolution"], ["partnerships"]), ("Sa'd al-Su'ud", "Caadacod", ["benevolence", "victory_of_soldiers", "harmony"], ["rebellion"]),
        ("Sa'd al-Akhbiyah", "Caadalachbia", ["protection_of_trees", "revenge", "stability"], ["fertility_magic"]), ("Al-Fargh al-Muqaddam", "Alpharg Almacadem", ["union_of_men", "health", "safety_of_buildings"], ["sea_voyages"]),
        ("Al-Fargh al-Mu'akhkhar", "Alpharg Almuehar", ["merchandise", "harvests", "healing"], ["lending_money"]), ("Batn al-Hut", "Albotaym", ["increase_of_harvests", "trade", "safe_passage"], ["loss"]),
    ]
    all_28_file = ROOT / "traditions" / "picatrix_latin_ms" / "picatrix_bj793_all_28.json"
    seed_file = ROOT / "templates" / "picatrix" / "picatrix_bj793_verified_seed_1_5.json"
    if not force_seed_only and all_28_file.exists():
        curated_by_idx = {int(i["mansion_index"]): i for i in json.loads(all_28_file.read_text(encoding="utf-8"))}
    else:
        curated_by_idx = {int(i["mansion_index"]): i for i in json.loads(seed_file.read_text(encoding="utf-8"))} if seed_file.exists() else {}
    span, out = 360.0 / 28.0, []
    for idx, (arabic, latin, good, bad) in enumerate(mansions_meta, start=1):
        rec = {"entity_id": f"picatrix:mansion:{idx:02d}", "tradition_id": "picatrix_latin_ms", "mansion_index": idx, "arabic_name_translit": arabic, "latin_name": latin, "zodiac_bounds_tropical": {"start_deg": round((idx - 1) * span, 6), "end_deg": 360.0 if idx == 28 else round(idx * span, 6)}, "primary_purposes": good, "prohibited_purposes": bad, "witness_id": "ms_krakow_bj793_picatrix", "locator": f"Liber I, Cap. IV (Mansion {idx})", "variants": [{"witness_id": "eebo_agrippa_1651_a26565", "locator": "Book II, Ch. XXXIII / XLVI", "diff_note": "Agrippa 1651 转述并附月宿护符图像志与熏香。"}]}
        src_extra = (None if force_seed_only else curated_by_idx.get(idx)) or ((existing_by_idx or {}).get(idx) if not force_seed_only else None) or curated_by_idx.get(idx)
        if src_extra:
            for k in ("manuscript_folio", "talismanic_image", "suffumigation", "correspondences", "variants"):
                if k in src_extra: rec[k] = src_extra[k]
        out.append(rec)
    return out

def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed-only", action="store_true", help="仅加载 1-5 宿种子（用于干净冒烟测试）")
    args = parser.parse_args()
    (ROOT / "sources").mkdir(parents=True, exist_ok=True)
    (ROOT / "traditions" / "agrippa_1533").mkdir(parents=True, exist_ok=True)
    (ROOT / "traditions" / "picatrix_latin_ms").mkdir(parents=True, exist_ok=True)
    (ROOT / "sources" / "witnesses.json").write_text(json.dumps(build_witnesses(), ensure_ascii=False, indent=2), encoding="utf-8", newline="\n")
    (ROOT / "traditions" / "agrippa_1533" / "kameas.json").write_text(json.dumps(build_agrippa_kameas(), ensure_ascii=False, indent=2), encoding="utf-8", newline="\n")
    m_path = ROOT / "traditions" / "picatrix_latin_ms" / "lunar_mansions.json"
    existing_map = {item["mansion_index"]: item for item in json.loads(m_path.read_text(encoding="utf-8"))} if (m_path.exists() and not args.seed_only) else None
    m_path.write_text(json.dumps(build_lunar_mansions(existing_map, force_seed_only=args.seed_only), ensure_ascii=False, indent=2), encoding="utf-8", newline="\n")

if __name__ == "__main__":
    main()
