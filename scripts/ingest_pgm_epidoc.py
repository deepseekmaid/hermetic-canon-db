#!/usr/bin/env python3
"""
从上游 papyri/idp.data (DCLP EpiDoc XML: PGM + Supplementum Magicum I-II, CC-BY-3.0)、
Kenyon 1893 (大英博物馆公有领域初刊本)、Monro-Allen / Samuel Butler 1898-1900 荷马底本 (CC-BY-4.0 / PD)
及维尔茨堡 Kyprianos / CopticScriptorium 科普特魔法语料 (ODbL-1.0 / CC-BY-4.0，单表严格隔离)
核校并维护第 9 大体系：希腊/科普特魔法纸莎草（pgm_ancient_papyri，v5.3.0 / 2.3.0）。

严格版权与许可隔离：
  - 仅提取与核验 EpiDoc <div type="edition"> 希腊/科普特原文与馆藏元数据；
  - 严禁混入 Hans Dieter Betz (1986)、Preisendanz 德文评注或 Bruno Currie 受限现代文本；
  - 零 NC（Non-Commercial）非商业许可数据；
  - ODbL-1.0 / ShareAlike 义务 100% 物理隔离于单表 pgm_coptic_magical_texts，绝不跨表污染 5 张希腊 PGM 表；
  - 全部等值数（Isopsephy）与图形阵（Schēmata）由 mcp_server.greek_isopsephy 实时零心算生成。
"""
from __future__ import annotations

import argparse
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mcp_server.engines.pgm_greek_ductus import PGM_CHARAKTERES_DUCTUS
from mcp_server.greek_isopsephy import compute_greek_isopsephy, generate_pgm_schema_grid
from mcp_server.homeromanteion import HOMEROMANTEION_ATHENA_ACROSTIC, extract_acrostic_first_five

CACHE_DIR = ROOT / "upstream_cache" / "idp_pgm_epidoc"
OUT_DIR = ROOT / "traditions" / "pgm_ancient_papyri"
TEI_NS = {"t": "http://www.tei-c.org/ns/1.0"}

# 48 canonical Voces Magicae / divine formulas (>= 45 required), verified live via compute_greek_isopsephy()
CURATED_VOCES_SPECS: list[tuple[str, str, str, str, str, str, str, str]] = [
    ("abrasax", "ΑΒΡΑΣΑΞ", "Abrasax", "sun", "pgm:i:262_347", "PGM I.303 / VIII.49", "Supreme 365-day solar-aeonic deity name whose seven letters equal the 365 days of the solar year.", "七字母总值精确等于回归年365日之至高太阳永世圣名。"),
    ("meithras", "ΜΕΙΘΡΑΣ", "Meithras", "sun", "pgm:iv:475_829", "PGM IV.482", "Orthographic spelling of Mithras with epsilon-iota explicitly calibrated so its Milesian isopsephy equals 365.", "以ΕΙΚ拼写使米利都等值数同样精确等于365之密特拉太阳神名。"),
    ("iao", "ΙΑΩ", "Iaō", "sun", "pgm:v:96_172", "PGM V.105 / XII.263", "Tri-vocalic Graeco-Egyptian supreme divine name spanning iota, alpha, and omega (811).", "贯通Ι-Α-Ω三元音之希腊-埃及核心至高圣名（等值数811）。"),
    ("ablanathanalba", "ΑΒΛΑΝΑΘΑΝΑΛΒΑ", "Ablanathanalba", "sun", "pgm:vi:1_47", "PGM VI.42 / XXXVI.168", "Thirteen-letter strict solar palindrome ('Thou art our Father') ubiquitously reduced into a 7-row pterygoma wing.", "十三字母严格回文圣名，常双向对称削减为七行倒三角翼形阵至中心Θ。"),
    ("akrammachamari", "ΑΚΡΑΜΜΑΧΑΜΑΡΙ", "Akrammachamari", "sun", "pgm:vii:795_845", "PGM VII.802 / XII.185", "Thirteen-letter solar-celestial power formula paired with Ablanathanalba on gems and phylacteries.", "十三字母天界威权圣名，常与阿布拉纳塔纳尔巴成对镌于宝石与护符。"),
    ("sesengenbarpharanges", "ΣΕΣΕΝΓΕΝΒΑΡΦΑΡΑΝΓΗΣ", "Sesengenbarpharangēs", "mars", "pgm:xib:1_14", "PGM XIb.9 / XXXVI.170", "Nineteen-letter protective and restraining royal formula of Syrian-Aramaic and Graeco-Egyptian syncretic lineage.", "十九字母护界制怒大圣名，常见于奥斯陆长卷与金属护身片。"),
    ("sabaoth", "ΣΑΒΑΩΘ", "Sabaōth", "saturn", "pgm:xic:1_21", "PGM XIc.15 / II.118", "Lord of Celestial Hosts invoked alongside Iaō and Adōnai across solar and planetary consecrations.", "天军之主圣名，在纸莎草祝圣礼中常与伊阿奥、阿多奈并列。"),
    ("adonai", "ΑΔΩΝΑΙ", "Adōnai", "sun", "pgm:ii:65_183", "PGM II.119 / LXII.30", "Sovereign divine title harmonized into the Graeco-Egyptian solar liturgy of Helios-Sarapis.", "主宰圣号，融入希腊-埃及赫利俄斯与萨拉皮斯礼拜仪轨。"),
    ("baphrenemoun", "ΒΑΦΡΕΝΕΜΟΥΝ", "Baphrenemoun", "sun", "pgm:viii:64_110", "PGM VIII.95", "Solar Soul-of-Ra formula opening the great 59-letter Ouroboros palindrome.", "拉神之魂太阳真言，亦为五十九字母大回文环之核心词根。"),
    ("iaeobaphrenemoun_59", "ΙΑΕΩΒΑΦΡΕΝΕΜΟΥΝΟΘΙΛΑΡΙΚΡΙΦΙΑΕΥΕΑΙΦΙΡΚΙΡΑΛΙΘΟΝΥΟΜΕΝΕΡΦΑΒΩΕΑΙ", "Iaeōbaphrenemoun...ōeai (59-letter Palindrome)", "sun", "pgm:xix:1_54", "PGM XIXa.4 / I.139 / IV.438", "Monumental 59-letter strict palindrome arranged in circular Ouroboros rings around solar talismans.", "五十九字母恢弘严格回文巨咒，常环绕衔尾蛇圆周首尾咬合排列。"),
    ("seven_vowels", "ΑΕΗΙΟΥΩ", "Seven Planetary Vowels (A-E-Ē-I-O-Y-Ō)", "mercury", "pgm:xiii:734_1077", "PGM XIII.762 / V.440", "Canonical ascending heptad of the seven Greek vowels sounding the seven planetary spheres.", "对应七大行星天球音阶之古典希腊七元音正序序列。"),
    ("arbathiao", "ΑΡΒΑΘΙΑΩ", "Arbathiaō", "jupiter", "pgm:v:96_172", "PGM V.135 / III.560", "Tetradic Iaō divine name ('Fourfold Iaō') central to the Stele of Jeu in BL Papyrus 46.", "四重伊阿奥圣名，为伦敦第46号纸莎草无头者圣碑核心呼号。"),
    ("semesilam", "ΣΕΜΕΣΙΛΑΜ", "Semesilam", "sun", "pgm:iv:930_1114", "PGM IV.995 / XII.243", "Eternal-Sun formula ('Shemesh Olam') chanted during solar lamp-scrying and ring consecrations.", "“永恒太阳”圣名，用于灯占直视与赫利墨斯血石指环开光。"),
    ("ereschigal", "ΕΡΕΣΧΙΓΑΛ", "Ereschigal", "moon", "pgm:ii:1_64", "PGM II.34 / IV.2485", "Chthonic underworld queen invoked within the lunar Aktiōphi-Ereschigal-Neboutosoualēth triad.", "冥界女王古名，于太阴仪轨中与阿克提奥菲组成三联呼号。"),
    ("neboutosoualeth", "ΝΕΒΟΥΤΟΣΟΥΑΛΗΘ", "Neboutosoualēth", "moon", "pgm:iv:2441_2621", "PGM IV.2486 / II.35", "Fifteen-letter lunar Hekate-Selene epithet paired with Aktiōphi and Ereschigal at moonrise.", "十五字母太阴赫卡忒秘号，于望月升起熏献时诵念。"),
    ("aktiophi", "ΑΚΤΙΩΦΙ", "Aktiōphi", "moon", "pgm:iv:2441_2621", "PGM IV.2484 / II.34", "Radiant lunar beam title opening the canonical triple invocation of Selene.", "太阴光辉圣号，开启塞勒涅三联祈请真言。"),
    ("arponchnouphi", "ΑΡΠΟΝΧΝΟΥΦΙ", "Arponchnouphi", "sun", "pgm:i:1_42", "PGM I.27 / XIII.805", "Horus-Chnoumis solar agathodaimon compound inscribed on heliotrope and natron tablets.", "荷鲁斯-克努米斯合体太阳善灵名，刻于血石与泡碱板。"),
    ("brintatenophri", "ΒΡΙΝΤΑΤΗΝΩΦΡΙ", "Brintatēnōphri", "sun", "pgm:xiii:1_343", "PGM XIII.207", "Solar-demiurgic formula paired with Arponchnouphi in the Eighth Book of Moses.", "《摩西第八书》中与阿尔庞克努菲配对之造物太阳真言。"),
    ("bainchoooch", "ΒΑΙΝΧΩΩΩΧ", "Bainchōōōch", "saturn", "pgm:lxxix:1_7", "PGM LXXIX.4 / XIII.808", "Graeco-Egyptian 'Soul of Darkness' (Ba-n-kukh) attested in Greek and Old Coptic restraining amulets.", "希腊-古科普特“幽暗之魂”圣名，实证于布拉格与莱顿制怒护符。"),
    ("chychbachych", "ΧΥΧΒΑΧΥΧ", "Chychbachych", "saturn", "pgm:xxxvi:1_34", "PGM XXXVI.18", "Primordial darkness-soul reduplicated invocation from Column I of the Oslo Magical Roll.", "奥斯陆长卷第一栏叠音幽暗神名。"),
    ("phre", "ΦΡΗ", "Phrē", "sun", "pgm:iii:1_164", "PGM III.110 / IV.640", "Egyptian solar name P-Rē ('The Sun') whose three letters sum to 608.", "古埃及太阳神拉之希腊转写圣名（等值数608）。"),
    ("thouth", "ΘΩΥΘ", "Thōyth", "mercury", "pgm:v:213_303", "PGM V.248 / VIII.28", "Graeco-Egyptian form of Thoth-Hermes, inventor of sacred letters and herbal remedies.", "托特-赫尔墨斯原典希腊拼写，万千文字与药石之创制者。"),
    ("osornophris", "ΟΣΟΡΝΩΦΡΙΣ", "Osornōphris", "saturn", "pgm:v:96_172", "PGM V.109", "Wsir-Wnn-nfr ('Osiris the Perpetually Good') proclaimed in the Akephalos Headless Rite.", "奥西里斯-温诺弗里斯圣名，见于无头者仪神格宣告。"),
    ("akephalos", "ΑΚΕΦΑΛΟΣ", "Akephalos", "sun", "pgm:v:96_172", "PGM V.98", "The Headless One, cosmic creator of heaven and earth with sight in the feet, invoked in BL Papyrus 46.", "无头创世神尊号，出自伦敦第46号纸莎草画师耶乌圣碑。"),
    ("pyramid_28_vowels", "ΑΕΕΗΗΗΙΙΙΙΟΟΟΟΟΥΥΥΥΥΥΩΩΩΩΩΩΩ", "28-Letter Stepped Seven-Vowel Pyramid", "moon", "pgm:xiii:343_646", "PGM XIII.475", "Arithmetic progression 1+2+3+4+5+6+7 = 28 lunar-mansion vowel sequence from the Leiden Ogdoad.", "1至7阶递增共二十八字母之七元音阶梯塔，契合太阴二十八宿周天。"),
    ("zagoure", "ΖΑΓΟΥΡΗ", "Zagourē", "sun", "pgm:v:96_172", "PGM V.136", "Fire-illumination sacred name paired with Pagourē on the Stele of Jeu.", "耶乌圣碑上与帕古雷对举之神火光明圣名。"),
    ("pagoure", "ΠΑΓΟΥΡΗ", "Pagourē", "sun", "pgm:v:96_172", "PGM V.137", "Twin sacred name answering Zagourē in the Akephalos headless invocation.", "无头者仪中与扎古雷相呼应之双生圣名。"),
    ("marmarauoth", "ΜΑΡΜΑΡΑΥΩΘ", "Marmarauōth", "sun", "pgm:iv:1115_1166", "PGM IV.1148 / VII.582", "Radiant Lord-of-Light Aramaic-Greek theonym engraved on gold and tin phylacteries.", "“万光之主”圣名，镌于金锡护身薄片以放光明。"),
    ("lailam", "ΛΑΙΛΑΜ", "Lailam", "sun", "pgm:iv:930_1114", "PGM IV.996 / VII.401", "Palindrome-adjacent aeonic formula ('Le-olam', Forever) paired with Semesilam.", "“永世无尽”圣词，常与塞梅西拉姆并诵于太阳灯占礼。"),
    ("chabrach", "ΧΑΒΡΑΧ", "Chabrach", "sun", "pgm:i:262_347", "PGM I.304", "Six-letter palindrome solar seal chanted over the seven-leafed laurel branch of Apollo.", "六字母严格回文日印，诵于阿波罗七叶月桂枝上。"),
    ("phnescher", "ΦΝΕΣΧΗΡ", "Phneschēr", "sun", "pgm:i:262_347", "PGM I.305", "Second laurel-leaf solar seal following Chabrach in the Berlin Apollonian oracle.", "柏林卷阿波罗神谕中紧随卡布拉克之第二桂叶圣印。"),
    ("phichro", "ΦΙΧΡΩ", "Phichrō", "sun", "pgm:i:262_347", "PGM I.305", "Third laurel-leaf solar seal in the seven-leaf Apollo invocation of P.Berol. 5025.", "柏林第5025号纸莎草七叶月桂神谕第三叶圣印。"),
    ("phnyro", "ΦΝΥΡΩ", "Phnyrō", "sun", "pgm:i:262_347", "PGM I.306", "Fourth laurel-leaf solar seal in P.Berol. 5025 completing the central tetrad.", "柏林第5025号纸莎草七叶月桂神谕第四叶中枢圣印。"),
    ("phochoboch", "ΦΩΧΩΒΩΧ", "Phōchōbōch", "sun", "pgm:i:262_347", "PGM I.306", "Omega-rich solar-fire seal closing the Berlin laurel-branch inscription.", "富含Ω元音之太阳火印，收束柏林卷七叶月桂铭文。"),
    ("salaman", "ΣΑΛΑΜΑΝ", "Salaman", "venus", "pgm:lii:1_26", "PGM LII.14 / TM 64592", "Peace-and-wholeness formula paired with Tarchich on Leipzig and Oslo protective slips.", "平安圆满圣词，实证于莱比锡与奥斯陆护身纸莎草。"),
    ("tarchei", "ΤΑΡΧΕΙ", "Tarchei", "venus", "pgm:lii:1_26", "PGM LII.15 / TM 64592", "Companion seal to Salaman in the first-century Leipzig thrasykardios logos.", "一世纪莱比锡《壮心真言》中与萨拉曼配对之护持圣印。"),
    ("barbariao", "ΒΑΡΒΑΡΙΑΩ", "Barbariaō", "mercury", "pgm:viii:1_63", "PGM VIII.29 / LXII.28", "Primordial Iaō-compound invoked in BL Papyrus 122 Hermes prayer and Leiden P.Warren 21.", "见于伦敦第122号赫尔墨斯祷文与莱顿悬灯占卷之古圣名。"),
    ("pyripeganyx", "ΠΥΡΙΠΗΓΑΝΥΞ", "Pyripēganyx", "mars", "pgm:xxxvi:1_34", "PGM XXXVI.22 / IV.1290", "Greek compound epithet ('Fount-of-Fire-in-Night') addressed to the polar and Typhonian forces.", "“暗夜火泉”复合神号，用于呼求北极枢轴与奥斯陆卷火威之力。"),
    ("damnameneus", "ΔΑΜΝΑΜΕΝΕΥΣ", "Damnameneus", "sun", "pgm:ii:65_183", "PGM II.84 / VI.38", "Classical Idaean Dactyl name ('The Tamer/Subduer') integrated into Phoebus-Helios hexameters.", "古典伊达指神“驯服者”古号，融入福玻斯-赫利俄斯六步格圣诗。"),
    ("maskelli", "ΜΑΣΚΕΛΛΙ", "Maskelli", "saturn", "pgm:iv:1275_1330", "PGM IV.1308 / XXXVI.340", "Opening member of the rhythmic cosmic-necessity chain Maskelli Maskellō.", "宇宙必然律连环真言之首词，统摄天轴与地界约束。"),
    ("maskello", "ΜΑΣΚΕΛΛΩ", "Maskellō", "saturn", "pgm:iv:1275_1330", "PGM IV.1308", "Omega-cadenced counterpart to Maskelli in the polar necessity formula.", "与玛斯凯利对偶收尾之Ω韵宇宙必然律真言。"),
    ("phnoukentabaoth", "ΦΝΟΥΚΕΝΤΑΒΑΩΘ", "Phnoukentabaōth", "mars", "pgm:iv:1275_1330", "PGM IV.1309", "Third member of the Maskelli cosmic-axis chain attested across papyri and curse tablets.", "玛斯凯利天轴连环咒第三圣名，广见于纸莎草与金属咒片。"),
    ("oreobazagra", "ΟΡΕΟΒΑΖΑΓΡΑ", "Oreobazagra", "mars", "pgm:iv:1275_1330", "PGM IV.1310", "Fourth member of the Maskelli necessity formula sealing polar invocations.", "玛斯凯利必然律连环咒第四圣名，封固极轴祈请。"),
    ("resichthon", "ΡΗΣΙΧΘΩΝ", "Rhēsichthōn", "saturn", "pgm:iv:1275_1330", "PGM IV.1311", "'Earth-Cleaver' Greek chthonic epithet fifth in the Maskelli chain.", "“裂地者”希腊复合神号，列玛斯凯利连环咒第五位。"),
    ("hippochthon", "ΙΠΠΟΧΘΩΝ", "Hippochthōn", "saturn", "pgm:iv:1275_1330", "PGM IV.1311", "'Earth-Steed' sixth epithet of the Maskelli chain.", "“地骏”神号，列玛斯凯利连环咒第六位。"),
    ("pyrichthon", "ΠΥΡΙΧΘΩΝ", "Pyrichthōn", "mars", "pgm:iv:1275_1330", "PGM IV.1312", "'Earth-Fire' seventh epithet completing the heptadic Maskelli chain.", "“地火”神号，圆满收束玛斯凯利七连圣名链。"),
    ("aemina_palindrome", "ΑΕΜΙΝΑΕΒΑΡΩΘΕΡΡΕΘΩΡΑΒΕΑΝΙΜΕΑ", "Aeminaebarōtherrethōrabeanimea (28-letter Palindrome)", "moon", "pgm:vii:579_590", "PGM VII.584 / IV.2390", "Twenty-eight-letter even-length palindrome engraved on protective lunar and healing foils.", "二十八字母偶长严格回文咒，契合月相周天，刻于护体金属薄片。"),
    ("aothabaoth", "ΑΩΘΑΒΑΩΘ", "Aōthabaōth", "jupiter", "pgm:v:96_172", "PGM V.138", "Alpha-Omega expansion of Sabaōth proclaimed in the climax of the Headless Rite.", "无头者仪高潮段宣诵之Α-Ω扩展萨巴奥特圣名。"),
]

CURATED_SCHEMATA_SPECS: list[tuple[str, str, str, str, str, str, str, str]] = [
    ("pgm:schema:pterygoma_ablanathanalba", "pterygoma_triangle", "Ablanathanalba 7-Row Palindrome Wing (Pterygōma)", "阿布拉纳塔纳尔巴七行回文翼形阵", "pgm:voces:ablanathanalba", "pgm:vi:1_47", "PGM VI.42 / XIXa.50", "kenyon_1893_british_museum_papyri"),
    ("pgm:schema:pterygoma_akrammachamari", "pterygoma_triangle", "Akrammachamari 13-Row Inverted Wing Formation", "阿克拉玛卡玛里十三行倒三角翼形阵", "pgm:voces:akrammachamari", "pgm:vii:795_845", "PGM VII.802 / XXXVI.172", "kenyon_1893_british_museum_papyri"),
    ("pgm:schema:vowel_square_7x7", "vowel_7x7_square", "Leiden Ogdoad 7×7 Cyclic Planetary Vowel Square", "莱顿摩西第八书 7×7 七元音循环方阵", "pgm:voces:seven_vowels", "pgm:xiii:734_1077", "PGM XIII.762-770 (Leiden J 395)", "idp_dclp_pgm_epidoc"),
    ("pgm:schema:botrydon_iao", "botrydon_diamond", "Iaō Grape-Cluster Symmetric Diamond (Botrydon)", "伊阿奥葡萄串菱形对称阵", "pgm:voces:iao", "pgm:v:96_172", "PGM V.105 / VII.583", "kenyon_1893_british_museum_papyri"),
    ("pgm:schema:ouroboros_59_palindrome", "palindrome_ring", "59-Letter Iaeōbaphrenemoun Tail-Biting Ouroboros Ring", "五十九字母巴弗雷内蒙衔尾蛇大回文环", "pgm:voces:iaeobaphrenemoun_59", "pgm:xix:1_54", "PGM XIXa.4 / XII.205", "idp_dclp_pgm_epidoc"),
    ("pgm:schema:climate_abrasax", "climate_right_triangle", "Abrasax 7-Step Solar Diminution Triangle (Klimaedon)", "阿布拉萨克斯七阶递减梯形阵", "pgm:voces:abrasax", "pgm:i:262_347", "PGM I.303 / XIXa.52", "idp_dclp_pgm_epidoc"),
    ("pgm:schema:climate_meithras", "climate_right_triangle", "Meithras (365) 7-Step Solar Diminution Triangle", "密特拉（365）七阶递减梯形阵", "pgm:voces:meithras", "pgm:iv:475_829", "PGM IV.482", "idp_dclp_pgm_epidoc"),
    ("pgm:schema:climate_sesengenbarpharangis", "climate_right_triangle", "Sesengenbarpharangēs 19-Step Restraining Triangle", "塞森根巴尔法兰格斯十九阶制怒梯阵", "pgm:voces:sesengenbarpharanges", "pgm:xxxvi:161_177", "PGM XXXVI.170", "idp_dclp_pgm_epidoc"),
    ("pgm:schema:pterygoma_aemina", "pterygoma_triangle", "Aeminaebarōtherrethōrabeanimea 14-Row Lunar Wing", "二十八字母太阴回文十四行翼形阵", "pgm:voces:aemina_palindrome", "pgm:vii:579_590", "PGM VII.584", "kenyon_1893_british_museum_papyri"),
    ("pgm:schema:botrydon_aehiouo", "botrydon_diamond", "Seven-Vowel 13-Row Heptadic Diamond (Botrydon)", "七元音十三行对称菱形阵", "pgm:voces:seven_vowels", "pgm:v:370_446", "PGM V.440 / XIII.815", "kenyon_1893_british_museum_papyri"),
    ("pgm:schema:climate_damnameneus", "climate_right_triangle", "Damnameneus 11-Step Apollonian Triangle", "达姆纳梅纽斯十一阶阿波罗梯阵", "pgm:voces:damnameneus", "pgm:ii:65_183", "PGM II.84", "kenyon_1893_british_museum_papyri"),
    ("pgm:schema:climate_semesilam", "climate_right_triangle", "Semesilam 9-Step Eternal-Sun Triangle", "塞梅西拉姆九阶永日梯阵", "pgm:voces:semesilam", "pgm:iv:930_1114", "PGM IV.995", "idp_dclp_pgm_epidoc"),
    ("pgm:schema:palindrome_ring_ablanathanalba", "palindrome_ring", "Ablanathanalba 13-Node Solar Palindrome Ring", "阿布拉纳塔纳尔巴十三节点回文圆环", "pgm:voces:ablanathanalba", "pgm:xxxvi:161_177", "PGM XXXVI.168", "idp_dclp_pgm_epidoc"),
    ("pgm:schema:climate_sabaoth", "climate_right_triangle", "Sabaōth 6-Step Phylactery Diminution Triangle", "萨巴奥特六阶护身梯形阵", "pgm:voces:sabaoth", "pgm:xic:1_21", "PGM XIc.15", "idp_dclp_pgm_epidoc"),
]


def _verify_epidoc_cache(spells: list[dict[str, Any]], cache_dir: Path) -> int:
    """Verify TM IDs against cached DCLP EpiDoc XML headers (ignoring <div type='bibliography'>)."""
    verified = 0
    if not cache_dir.is_dir():
        return 0
    for sp in spells:
        xml_p = cache_dir / f"TM_{sp['tm_id']}.xml"
        if not xml_p.is_file():
            continue
        root = ET.parse(xml_p).getroot()
        tm_els = [el.text.strip() for el in root.findall(".//t:idno[@type='TM']", TEI_NS) if el.text]
        if sp["tm_id"] in tm_els:
            verified += 1
    return verified


def build_pgm_datasets(cache_dir: Path = CACHE_DIR, smoke_test: bool = False) -> dict[str, Any]:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    spells_p = OUT_DIR / "papyri_texts_44.json"
    homero_p = OUT_DIR / "homeromanteion_216.json"
    coptic_p = OUT_DIR / "coptic_magical_texts.json"

    if not spells_p.is_file() or not homero_p.is_file() or not coptic_p.is_file():
        raise FileNotFoundError(
            "Canonical Wave 6B PGM/Homeromanteion/Coptic JSON datasets must exist under traditions/pgm_ancient_papyri/"
        )

    spells: list[dict[str, Any]] = json.loads(spells_p.read_text(encoding="utf-8"))
    homero: list[dict[str, Any]] = json.loads(homero_p.read_text(encoding="utf-8"))
    coptic: list[dict[str, Any]] = json.loads(coptic_p.read_text(encoding="utf-8"))

    assert len(spells) >= 160, f"Expected >= 160 PGM/Suppl.Mag. spells, got {len(spells)}"
    assert len(homero) == 216, f"Expected 216 Homeromanteion throws, got {len(homero)}"
    assert extract_acrostic_first_five(homero) == HOMEROMANTEION_ATHENA_ACROSTIC
    assert len(coptic) >= 50, f"Expected >= 50 Coptic magical texts, got {len(coptic)}"

    verified_xml_cnt = 0 if smoke_test else _verify_epidoc_cache(spells, cache_dir)

    voces_list: list[dict[str, Any]] = []
    voces_by_id: dict[str, dict[str, Any]] = {}
    for slug, grk, translit, planet_deity, spell_id, loc, note_en, note_zh in CURATED_VOCES_SPECS:
        iso = compute_greek_isopsephy(grk)
        vid = f"pgm:voces:{slug}"
        v_obj = {
            "voces_id": vid,
            "tradition_id": "pgm_ancient_papyri",
            "greek_formula": iso["normalized_greek"],
            "transliteration": translit,
            "letter_count": iso["letter_count"],
            "isopsephy_value": iso["total_value"],
            "digital_root": iso["digital_root"],
            "is_palindrome": iso["is_palindrome"],
            "vowel_counts": iso["vowel_counts"],
            "associated_planet_or_deity": planet_deity,
            "function_note_en": note_en,
            "function_note_zh": note_zh,
            "attestation_spell_id": spell_id,
            "locator": loc,
            "witness_id": "kenyon_1893_british_museum_papyri" if ":v:" in spell_id or ":vi:" in spell_id or ":ii:" in spell_id else "idp_dclp_pgm_epidoc",
        }
        voces_list.append(v_obj)
        voces_by_id[vid] = v_obj

    schemata_list: list[dict[str, Any]] = []
    for sc_id, sc_kind, t_en, t_zh, vid, spell_id, loc, wid in CURATED_SCHEMATA_SPECS:
        base_f = voces_by_id[vid]["greek_formula"]
        grid = generate_pgm_schema_grid(base_f, sc_kind)
        schemata_list.append({
            "schema_id": sc_id,
            "tradition_id": "pgm_ancient_papyri",
            "schema_kind": sc_kind,
            "title_en": t_en,
            "title_zh": t_zh,
            "voces_id": vid,
            "attestation_spell_id": spell_id,
            "base_formula": grid["base_formula"],
            "rows": grid["rows"],
            "row_count": grid["row_count"],
            "total_chars": grid["total_chars"],
            "locator": loc,
            "witness_id": wid,
        })

    charakteres_list: list[dict[str, Any]] = []
    for cid, cspec in PGM_CHARAKTERES_DUCTUS.items():
        charakteres_list.append({
            "charakter_id": cid,
            "tradition_id": "pgm_ancient_papyri",
            "name_en": cspec["name_en"],
            "name_zh": cspec["name_zh"],
            "attestation_spell_id": cspec["attestation_spell_id"],
            "shelfmark": cspec["shelfmark"],
            "pgm_locator": cspec["pgm_locator"],
            "stem_stroke_count": cspec["stem_stroke_count"],
            "ringlet_count": cspec["ringlet_count"],
            "geometry_sha256": cspec["geometry_sha256"],
            "ritual_usage_en": cspec["ritual_usage_en"],
            "ritual_usage_zh": cspec["ritual_usage_zh"],
            "witness_id": cspec["witness_id"],
        })

    # Write deterministic JSON outputs without mutating tracked primary datasets
    (OUT_DIR / "voces_magicae_48.json").write_text(json.dumps(voces_list, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (OUT_DIR / "schemata_templates_14.json").write_text(json.dumps(schemata_list, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (OUT_DIR / "charakteres_catalog_24.json").write_text(json.dumps(charakteres_list, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    sm_cnt = sum(1 for s in spells if s["pgm_id"].startswith("Suppl.Mag."))
    print(
        f"[PASS] PGM Wave 6B datasets verified -> spells={len(spells)} (Suppl.Mag.={sm_cnt}, DCLP_XML_verified={verified_xml_cnt}), "
        f"homeromanteion={len(homero)}, coptic={len(coptic)}, voces={len(voces_list)}, schemata={len(schemata_list)}, charakteres={len(charakteres_list)}"
    )
    return {
        "spells": len(spells),
        "suppl_mag": sm_cnt,
        "homeromanteion": len(homero),
        "coptic": len(coptic),
        "verified_xml_cnt": verified_xml_cnt,
        "voces": len(voces_list),
        "schemata": len(schemata_list),
        "charakteres": len(charakteres_list),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify & sync Wave 6B PGM, Homeromanteion, and Coptic datasets.")
    parser.add_argument("--cache-dir", type=Path, default=CACHE_DIR)
    parser.add_argument("--smoke-test", action="store_true")
    args = parser.parse_args()
    build_pgm_datasets(cache_dir=args.cache_dir, smoke_test=args.smoke_test)


if __name__ == "__main__":
    main()
