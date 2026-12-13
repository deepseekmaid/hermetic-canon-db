#!/usr/bin/env python3
"""
将《Picatrix》拉丁原典（Pingree 1986 校勘本所载 13 世纪中世纪拉丁正文，
对应 Krakow MS BJ 793 / siglum K 之 Liber I Cap. IV [I iv 2-29] 与 Liber IV Cap. IX [IV ix 29-56]）
精准替换 traditions/picatrix_latin_ms/picatrix_bj793_all_28.json 第 6–28 宿，
彻底消除 Agrippa 1651 英文转述，达成 28/28 一手拉丁抄本原文 (`la` / `ms_krakow_bj793_picatrix`)。
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ALL_28_PATH = ROOT / "traditions" / "picatrix_latin_ms" / "picatrix_bj793_all_28.json"

# 全部第 6–28 宿均逐字核自本地缓存的 Warburg Institute Pingree 1986 PDF
# 与 picatrix_pingree_djvu.txt 交叉校勘（仅提取中世纪公有领域拉丁正文）。
MANSIONS_6_28_LATIN: dict[int, dict] = {
    6: {
        "manuscript_folio": "MS BJ 793 (K) — Picatrix Liber I Cap. IV (§ 7) & Liber IV Cap. IX (§ 34)",
        "talismanic_image": {
            "latin_excerpt": (
                "Sexta mansio est Achaya, et est ad amorem inter duos ponendum. "
                "Cum enim Luna fuerit in hac mansione, facias ex cera alba duas ymagines insimul amplexantes, "
                "quas in panno serico albo involvas. Et eas cum ligno aloes et ambra suffumigabis, "
                "et dicas: Tu, Nedeyrahe, coniunge talem et talem, et inter eos pone amiciciam et amorem."
            ),
            "iconography_summary": "白蜡塑二人相拥像，以白丝绸包裹",
            "material_medium": "white wax figures wrapped in white silk cloth",
            "wax_or_ink_color": "white",
            "excerpt_witness_id": "ms_krakow_bj793_picatrix",
            "excerpt_language": "la",
        },
        "suffumigation": {
            "ingredients": ["lignum_aloes", "ambergris"],
            "latin_terms": ["lignum aloes", "ambra"],
            "ritual_note": "以沉香木与龙涎香/琥珀熏制，祈请宿神 Nedeyrahe 促成二人爱慕与和合",
        },
        "correspondences": {
            "incense_aromatics": ["lignum_aloes", "ambergris"],
            "ring_or_seal_metal": "white_wax",
            "associated_entities": ["Nedeyrahe"],
        },
        "variants": [
            {
                "witness_id": "eebo_agrippa_1651_a26565",
                "locator": "Book II, Ch. XLVI (Mansion 6)",
                "diff_note": "Agrippa 1651 简述为白蜡印二人相拥并熏以沉香与琥珀，略去白丝绸包裹及宿神名 Nedeyrahe。",
            }
        ],
    },
    7: {
        "manuscript_folio": "MS BJ 793 (K) — Picatrix Liber I Cap. IV (§ 8) & Liber IV Cap. IX (§ 35)",
        "talismanic_image": {
            "latin_excerpt": (
                "Septima mansio est Aldira, et est ad acquirendum omne bonum. "
                "Cum autem Luna hanc perambulaverit mansionem, facias sigillum ex argento, "
                "in quo sculpes ymaginem hominis suis vestimentis induti suasque manus versus celum extendentis "
                "in similitudine hominis orantis et supplicantis; in pectore quidem ipsius scribas nomen domini istius mansionis. "
                "Et cum rebus bonum habentibus odorem suffumigabis, et dicas: Tu, Siely, tale et tale quid facias, et meam adimpleas peticionem."
            ),
            "iconography_summary": "白银印章上镌刻衣冠整洁、双手举向苍穹祈祷状之男子像，胸前铭刻宿神名",
            "material_medium": "silver seal",
            "wax_or_ink_color": "silver",
            "excerpt_witness_id": "ms_krakow_bj793_picatrix",
            "excerpt_language": "la",
        },
        "suffumigation": {
            "ingredients": ["sweet_odors"],
            "latin_terms": ["res bonum habentes odorem"],
            "ritual_note": "以芬芳香料熏制并随身佩戴白银印章，祈请宿神 Siely/Selehe 获致诸般善果",
        },
        "correspondences": {
            "incense_aromatics": ["sweet_odors"],
            "ring_or_seal_metal": "silver",
            "associated_entities": ["Siely", "Selehe"],
        },
        "variants": [
            {
                "witness_id": "eebo_agrippa_1651_a26565",
                "locator": "Book II, Ch. XLVI (Mansion 7)",
                "diff_note": "Agrippa 1651 亦载白银刻举手祈祷之衣冠男子像并熏以芳物；Picatrix 原典另载胸前铭刻宿神名 Siely/Selehe。",
            }
        ],
    },
    8: {
        "manuscript_folio": "MS BJ 793 (K) — Picatrix Liber I Cap. IV (§ 9) & Liber IV Cap. IX (§ 36)",
        "talismanic_image": {
            "latin_excerpt": (
                "Octava mansio est Annathra, et est ad victoriam acquirendam. "
                "Cum autem Luna peragraverit istam mansionem, facias ex stanno ymaginem aquile faciem hominis habentis; "
                "et in pectore eius scribas nomen domini istius mansionis. "
                "Quod cum sulfure suffumigabis, et dicas: Tu, Annediex, facias mihi tale quid, et mihi compleas talem peticionem."
            ),
            "iconography_summary": "锡制人面鹰像，胸前铭刻宿神名 Annediex",
            "material_medium": "tin figure",
            "wax_or_ink_color": "tin",
            "excerpt_witness_id": "ms_krakow_bj793_picatrix",
            "excerpt_language": "la",
        },
        "suffumigation": {
            "ingredients": ["sulfur"],
            "latin_terms": ["sulfur"],
            "ritual_note": "以硫磺熏制，持于军前祈请宿神 Annediex 以获战阵胜利",
        },
        "correspondences": {
            "incense_aromatics": ["sulfur"],
            "ring_or_seal_metal": "tin",
            "associated_entities": ["Annediex"],
        },
        "variants": [
            {
                "witness_id": "eebo_agrippa_1651_a26565",
                "locator": "Book II, Ch. XLVI (Mansion 8)",
                "diff_note": "Agrippa 1651 与 Picatrix 一致载锡制人面鹰像与硫磺熏香，原典明确宿神名为 Annediex。",
            }
        ],
    },
    9: {
        "manuscript_folio": "MS BJ 793 (K) — Picatrix Liber I Cap. IV (§ 10) & Liber IV Cap. IX (§ 37)",
        "talismanic_image": {
            "latin_excerpt": (
                "Nona mansio est Atarfa, et est ad infirmandum. "
                "Cum autem Luna hanc perambulaverit mansionem, facias ex plumbo formam hominis virga carentis "
                "suasque manus super oculos tenentis; et in suo collo scribas nomen domini huius mansionis. "
                "Quam cum resina pini suffumigabis, et dicas: Tu, Raubel, facias talem filiam talis in infirmitatem cadere "
                "vel ex ipsa talis filia sanguinem currere facias."
            ),
            "iconography_summary": "铅制掩目且无阳具之人形，颈部铭刻宿神名 Raubel",
            "material_medium": "lead figure",
            "wax_or_ink_color": "lead",
            "excerpt_witness_id": "ms_krakow_bj793_picatrix",
            "excerpt_language": "la",
        },
        "suffumigation": {
            "ingredients": ["pine_resin"],
            "latin_terms": ["resina pini"],
            "ritual_note": "以松脂熏制，原典载用于致疾与出血之术（属凶宿操作）",
        },
        "correspondences": {
            "incense_aromatics": ["pine_resin"],
            "ring_or_seal_metal": "lead",
            "associated_entities": ["Raubel"],
        },
        "variants": [
            {
                "witness_id": "eebo_agrippa_1651_a26565",
                "locator": "Book II, Ch. XLVI (Mansion 9)",
                "diff_note": "Agrippa 1651 转述为铅制掩目失势人形及松脂熏香，Picatrix 原典载颈部刻宿神名 Raubel。",
            }
        ],
    },
    10: {
        "manuscript_folio": "MS BJ 793 (K) — Picatrix Liber I Cap. IV (§ 11) & Liber IV Cap. IX (§ 38)",
        "talismanic_image": {
            "latin_excerpt": (
                "Decima mansio est Algebha, et est ad sanandum infirmos et facere leviter parere mulierem. "
                "Cum vero Luna hanc percurrerit mansionem, facias ex auro vel latone formam capitis leonis; "
                "et desuper eum scribas nomen domini istius mansionis. Quam cum ambra suffumigabis, "
                "et dicas: Tu, Aredafir, eleva dolores, languores et infirmitates a meo corpore "
                "et a corpore cuiuslibet comedentis vel bibentis liquorem in quo hoc sigillum fuerit lavatum."
            ),
            "iconography_summary": "黄金或黄铜制狮首印章，其上铭刻宿神名 Aredafir",
            "material_medium": "gold or brass (latten) lion-head seal",
            "wax_or_ink_color": "gold",
            "excerpt_witness_id": "ms_krakow_bj793_picatrix",
            "excerpt_language": "la",
        },
        "suffumigation": {
            "ingredients": ["ambergris"],
            "latin_terms": ["ambra"],
            "ritual_note": "每日以龙涎香/琥珀熏制，可令病患佩戴或浸水饮用，主疗疾与助产",
        },
        "correspondences": {
            "incense_aromatics": ["ambergris"],
            "ring_or_seal_metal": "gold",
            "associated_entities": ["Aredafir"],
        },
        "variants": [
            {
                "witness_id": "eebo_agrippa_1651_a26565",
                "locator": "Book II, Ch. XLVI (Mansion 10)",
                "diff_note": "Agrippa 1651 仅作纯金狮首像；Picatrix 原典允许黄金或黄铜（ex auro vel latone）并载宿神名 Aredafir 与浸液疗法。",
            }
        ],
    },
    11: {
        "manuscript_folio": "MS BJ 793 (K) — Picatrix Liber I Cap. IV (§ 12) & Liber IV Cap. IX (§ 39)",
        "talismanic_image": {
            "latin_excerpt": (
                "Undecima mansio est Azobra, et est ut timearis et bene recipiaris. "
                "Cum vero Luna in hac fuerit mansione, facias in tabula aurea figuram hominis supra leonem equitantis, "
                "dardum in dextra tenentis, sinistram vero tenentis super leonis auriculam; "
                "et in directo istius figure scribas nomen domini istius mansionis. "
                "Et dicas: Tu, Necol, da mihi gloriam ut timear ab hominibus et ut cuncti me videntes me timeant, "
                "et placare corda regum, dominorum et altorum virorum ut me recipiant bene et honorent."
            ),
            "iconography_summary": "金片上刻骑狮武士像：右手持短矛、左手按狮耳，正面铭刻宿神名 Necol",
            "material_medium": "gold tablet (tabula aurea)",
            "wax_or_ink_color": "gold",
            "excerpt_witness_id": "ms_krakow_bj793_picatrix",
            "excerpt_language": "la",
        },
        "suffumigation": {
            "ingredients": ["unspecified_in_iv_ix"],
            "latin_terms": ["(nulla suffumigatio in IV ix 39)"],
            "ritual_note": "Picatrix IV ix 39 未指定熏香，嘱随身携带金片并祈请宿神 Necol 以获威望与君王礼遇",
        },
        "correspondences": {
            "incense_aromatics": [],
            "ring_or_seal_metal": "gold",
            "associated_entities": ["Necol"],
        },
        "variants": [
            {
                "witness_id": "eebo_agrippa_1651_a26565",
                "locator": "Book II, Ch. XLVI (Mansion 11)",
                "diff_note": "Agrippa 1651 补充以藏红花与芳香物熏制；Picatrix IV ix 39 拉丁原典未列熏香，仅载金片与宿神 Necol 祷词。",
            }
        ],
    },
    12: {
        "manuscript_folio": "MS BJ 793 (K) — Picatrix Liber I Cap. IV (§ 13) & Liber IV Cap. IX (§ 40)",
        "talismanic_image": {
            "latin_excerpt": (
                "Duodecima mansio est Azarfa, et est ad separandum duos ab invicem se diligentes. "
                "Cum vero Luna hanc perambulaverit mansionem, facias in plumbo nigro figuram draconis cum homine litigantis; "
                "et in directo ipsius figure scribas nomen domini istius mansionis. "
                "Quam cum capillis leonis cum assa fetida mixtis suffumigabis, et dicas: "
                "Tu, Abdizu, disiunge et separa talem a tali. Et in loco quem volueris hanc ymaginem sepelias."
            ),
            "iconography_summary": "黑铅上刻人与巨龙搏斗像，正面铭刻宿神名 Abdizu",
            "material_medium": "black lead tablet",
            "wax_or_ink_color": "black",
            "excerpt_witness_id": "ms_krakow_bj793_picatrix",
            "excerpt_language": "la",
        },
        "suffumigation": {
            "ingredients": ["lion_hair", "asafoetida"],
            "latin_terms": ["capilli leonis", "assa fetida"],
            "ritual_note": "以狮毛混阿魏熏制并埋于指定处，祈请宿神 Abdizu 离间相爱二人",
        },
        "correspondences": {
            "incense_aromatics": ["lion_hair", "asafoetida"],
            "ring_or_seal_metal": "black_lead",
            "associated_entities": ["Abdizu"],
        },
        "variants": [
            {
                "witness_id": "eebo_agrippa_1651_a26565",
                "locator": "Book II, Ch. XLVI (Mansion 12)",
                "diff_note": "Agrippa 1651 亦载黑铅刻人龙相争像及狮毛阿魏熏香，Picatrix 原典载宿神名 Abdizu 与埋藏仪式。",
            }
        ],
    },
    13: {
        "manuscript_folio": "MS BJ 793 (K) — Picatrix Liber I Cap. IV (§ 14) & Liber IV Cap. IX (§ 41)",
        "talismanic_image": {
            "latin_excerpt": (
                "Tercia decima mansio est Alahue, et est ad solvendum hominem qui cum muliere agere non potest "
                "et ad inter virum et mulierem ponendum amorem. Cum enim Luna hanc perambulaverit mansionem, "
                "facias ex cera rubea ymaginem hominis rictantis (scilicet, prepucium habentis rectum); "
                "et ex cera alba facias ymaginem mulieris. Quas ymagines ambas adiungas insimul amplexantes, "
                "et eas cum ligno aloes et ambra suffumigabis. Et ipsas in panno albo serico in aqua rosacea balneatas involvas."
            ),
            "iconography_summary": "红蜡塑男子像与白蜡塑女子像相拥结合，浸玫瑰水后以白丝绸包裹，各铭所欲者之名",
            "material_medium": "red wax and white wax figures wrapped in white silk bathed in rosewater",
            "wax_or_ink_color": "red_and_white",
            "excerpt_witness_id": "ms_krakow_bj793_picatrix",
            "excerpt_language": "la",
        },
        "suffumigation": {
            "ingredients": ["lignum_aloes", "ambergris", "rosewater"],
            "latin_terms": ["lignum aloes", "ambra", "aqua rosacea"],
            "ritual_note": "以沉香木与龙涎香熏制并浸玫瑰水，主解男女束缚与促成爱合（宿神 Azerut）",
        },
        "correspondences": {
            "incense_aromatics": ["lignum_aloes", "ambergris"],
            "ring_or_seal_metal": "red_and_white_wax",
            "associated_entities": ["Azerut"],
        },
        "variants": [
            {
                "witness_id": "eebo_agrippa_1651_a26565",
                "locator": "Book II, Ch. XLVI (Mansion 13)",
                "diff_note": "Agrippa 1651 保留红蜡男像与白蜡女像相拥、沉香与琥珀熏香，略去玫瑰水浸润与宿神 Azerut。",
            }
        ],
    },
    14: {
        "manuscript_folio": "MS BJ 793 (K) — Picatrix Liber I Cap. IV (§ 15) & Liber IV Cap. IX (§ 42)",
        "talismanic_image": {
            "latin_excerpt": (
                "Quarta decima mansio est Azimech, et est ad separandum hominem a muliere. "
                "Cum autem Luna hanc perambulaverit mansionem, ex ere rubeo facias ymaginem canis suam caudam proprio ore capientis. "
                "Quam cum capillis canis et capillis gatti suffumigabis, et dicas: "
                "Tu, Erdegel, disiunge et divide talem a tali muliere inimicicia et mala voluntate."
            ),
            "iconography_summary": "红铜制犬口衔尾像",
            "material_medium": "red copper figure (es rubeum)",
            "wax_or_ink_color": "copper",
            "excerpt_witness_id": "ms_krakow_bj793_picatrix",
            "excerpt_language": "la",
        },
        "suffumigation": {
            "ingredients": ["dog_hair", "cat_hair"],
            "latin_terms": ["capilli canis", "capilli gatti"],
            "ritual_note": "以犬毛与猫毛熏制后埋藏，祈请宿神 Erdegel 离间男女",
        },
        "correspondences": {
            "incense_aromatics": ["dog_hair", "cat_hair"],
            "ring_or_seal_metal": "red_copper",
            "associated_entities": ["Erdegel"],
        },
        "variants": [
            {
                "witness_id": "eebo_agrippa_1651_a26565",
                "locator": "Book II, Ch. XLVI (Mansion 14)",
                "diff_note": "Agrippa 1651 与 Picatrix 一致载红铜衔尾犬像与犬猫毛熏香，原典明确宿神名为 Erdegel。",
            }
        ],
    },
    15: {
        "manuscript_folio": "MS BJ 793 (K) — Picatrix Liber I Cap. IV (§ 16) & Liber IV Cap. IX (§ 43)",
        "talismanic_image": {
            "latin_excerpt": (
                "Quinta decima mansio est Algafra, et est ad acquirendum amiciciam et bonam voluntatem. "
                "Cum vero Luna fuerit in eadem mansione, facias ex enque sigillum, in quo facias figuram hominis sedentis, "
                "cartam in manu tenentis in similitudine ac si legeret in ipsa. "
                "Et cum thure et nuce muscata suffumigabis eum, et dicas: "
                "Tu, Achalich, mihi tale et tale quid facias, et talem mihi compleas peticionem."
            ),
            "iconography_summary": "铜锡合金（enque）印章上刻男子端坐手持书卷诵读状像",
            "material_medium": "copper/lead-tin alloy seal (enque)",
            "wax_or_ink_color": "bronze",
            "excerpt_witness_id": "ms_krakow_bj793_picatrix",
            "excerpt_language": "la",
        },
        "suffumigation": {
            "ingredients": ["frankincense", "nutmeg"],
            "latin_terms": ["thus", "nux muscata"],
            "ritual_note": "以乳香与肉豆蔻熏制并随身佩戴，祈请宿神 Achalich 获致友谊与善意",
        },
        "correspondences": {
            "incense_aromatics": ["frankincense", "nutmeg"],
            "ring_or_seal_metal": "enque_alloy",
            "associated_entities": ["Achalich"],
        },
        "variants": [
            {
                "witness_id": "eebo_agrippa_1651_a26565",
                "locator": "Book II, Ch. XLVI (Mansion 15)",
                "diff_note": "Agrippa 1651 写作手持书信而坐之人像（未指明材质），Picatrix 原典明载材质为 enque（阿拉伯语 anuk/合金）及宿神 Achalich。",
            }
        ],
    },
    16: {
        "manuscript_folio": "MS BJ 793 (K) — Picatrix Liber I Cap. IV (§ 17) & Liber IV Cap. IX (§ 44)",
        "talismanic_image": {
            "latin_excerpt": (
                "Sexta decima mansio est Azebene, et est ad lucrandum in mercimoniis (videlicet, in vendere et emere). "
                "Cum enim Luna hanc peragraverit mansionem, facias in lamina argentea figuram hominis super cathedram sedentis "
                "et in eius manibus tenentis balancias. Quam cum speciebus odoriferis suffumigabis, "
                "et eam ostendas stellis omni nocte usque ad septem noctes, dicendo: "
                "Tu, Azeruch, mihi tale et tale quid facias, et talem mihi compleas peticionem."
            ),
            "iconography_summary": "银片上刻男子坐于宝座手持天平像",
            "material_medium": "silver plate (lamina argentea)",
            "wax_or_ink_color": "silver",
            "excerpt_witness_id": "ms_krakow_bj793_picatrix",
            "excerpt_language": "la",
        },
        "suffumigation": {
            "ingredients": ["sweet_spices"],
            "latin_terms": ["species odorifere"],
            "ritual_note": "以芳香香料熏制并连续七夜向星辰展示，祈请宿神 Azeruch 助商贸买卖获利",
        },
        "correspondences": {
            "incense_aromatics": ["sweet_spices"],
            "ring_or_seal_metal": "silver",
            "associated_entities": ["Azeruch"],
        },
        "variants": [
            {
                "witness_id": "eebo_agrippa_1651_a26565",
                "locator": "Book II, Ch. XLVI (Mansion 16)",
                "diff_note": "Agrippa 1651 载银印刻商贾坐椅持天平像；Picatrix 原典另载连续七夜向星辰展示及宿神名 Azeruch。",
            }
        ],
    },
    17: {
        "manuscript_folio": "MS BJ 793 (K) — Picatrix Liber I Cap. IV (§ 18) & Liber IV Cap. IX (§ 45)",
        "talismanic_image": {
            "latin_excerpt": (
                "Septima decima mansio est Alichil, et est ut latro non intret domum ad aliquid furandum ibidem. "
                "Cum autem Luna in eadem permanserit mansione, facias figuram simie in sigillo ferreo, "
                "manum suam super eius spatulam tenentis. Quam cum capillis simie et capillis muris femine suffumigabis, "
                "et ipsam in pelle simie involvas. Postea subterrabis eam in domo tua, et dicas: "
                "Tu, Adrieb, custodias omnia mea et omnia que in ista domo existant; nec aliquis eam ingrediatur latro."
            ),
            "iconography_summary": "铁印上刻单手搭肩之猿猴像，以猿皮包裹埋于宅中",
            "material_medium": "iron seal wrapped in ape skin",
            "wax_or_ink_color": "iron",
            "excerpt_witness_id": "ms_krakow_bj793_picatrix",
            "excerpt_language": "la",
        },
        "suffumigation": {
            "ingredients": ["ape_hair", "female_mouse_hair"],
            "latin_terms": ["capilli simie", "capilli muris femine"],
            "ritual_note": "以猿毛与雌鼠毛熏制、裹以猿皮埋于宅中，祈请宿神 Adrieb 防盗护宅",
        },
        "correspondences": {
            "incense_aromatics": ["ape_hair", "female_mouse_hair"],
            "ring_or_seal_metal": "iron",
            "associated_entities": ["Adrieb"],
        },
        "variants": [
            {
                "witness_id": "eebo_agrippa_1651_a26565",
                "locator": "Book II, Ch. XLVI (Mansion 17)",
                "diff_note": "Agrippa 1651 仅载铁印猿像与猿毛熏香；Picatrix 原典增载雌鼠毛熏香、猿皮包裹埋宅及宿神名 Adrieb。",
            }
        ],
    },
    18: {
        "manuscript_folio": "MS BJ 793 (K) — Picatrix Liber I Cap. IV (§ 19) & Liber IV Cap. IX (§ 46)",
        "talismanic_image": {
            "latin_excerpt": (
                "Octava decima mansio est Alcab, et est ad febrem et ventris dolorem auferendum. "
                "Cum autem Luna hanc peragraverit mansionem, facias ex ere ymaginem colubri caudam super ipsius caput tenentis. "
                "Quam cum cornu cervi suffumigabis, et dicas: Tu, Egribel, custodi hanc domum meam "
                "ut eam coluber aliquis non ingrediatur nec aliqua alia bestia mala. "
                "Si quis autem febrem aut ventris dolorem paciatur, hanc ymaginem secum deferat; et liberabitur statim."
            ),
            "iconography_summary": "铜制尾覆于首之毒蛇像",
            "material_medium": "copper figure (es)",
            "wax_or_ink_color": "copper",
            "excerpt_witness_id": "ms_krakow_bj793_picatrix",
            "excerpt_language": "la",
        },
        "suffumigation": {
            "ingredients": ["hartshorn"],
            "latin_terms": ["cornu cervi"],
            "ritual_note": "以鹿角熏制，置于器皿埋宅可驱蛇虫恶兽，随身佩戴可除热病与腹痛（宿神 Egribel）",
        },
        "correspondences": {
            "incense_aromatics": ["hartshorn"],
            "ring_or_seal_metal": "copper",
            "associated_entities": ["Egribel"],
        },
        "variants": [
            {
                "witness_id": "eebo_agrippa_1651_a26565",
                "locator": "Book II, Ch. XLVI (Mansion 18)",
                "diff_note": "Agrippa 1651 与 Picatrix 一致载铜蛇尾覆首像与鹿角熏香，原典明载宿神名 Egribel 与置器埋宅驱蛇之法。",
            }
        ],
    },
    19: {
        "manuscript_folio": "MS BJ 793 (K) — Picatrix Liber I Cap. IV (§ 20) & Liber IV Cap. IX (§ 47)",
        "talismanic_image": {
            "latin_excerpt": (
                "Nona decima mansio est Axaula, et est ad faciendum currere sanguinem ex muliere. "
                "Cum autem Luna hanc perambulaverit mansionem, facias ex henc (quod est una maneries eris) sigillum, "
                "in quo sculpes formam mulieris manus suas super faciem tenentis. "
                "Quam cum storace liquido suffumigabis, et dicas: Tu, Annucel, facias sanguinem decurrere talis mulieris. "
                "Si vero mulier hanc ymaginem supra coxas ligatam habuerit, leviter et absque periculo pariet."
            ),
            "iconography_summary": "铜合金（henc）印章上刻双手掩面之女子像",
            "material_medium": "copper alloy seal (henc / una maneries eris)",
            "wax_or_ink_color": "copper",
            "excerpt_witness_id": "ms_krakow_bj793_picatrix",
            "excerpt_language": "la",
        },
        "suffumigation": {
            "ingredients": ["liquid_storax"],
            "latin_terms": ["storax liquida"],
            "ritual_note": "以液态苏合香熏制，祈请宿神 Annucel 促妇人行经，系于股上亦可顺产无虞",
        },
        "correspondences": {
            "incense_aromatics": ["liquid_storax"],
            "ring_or_seal_metal": "copper_henc",
            "associated_entities": ["Annucel"],
        },
        "variants": [
            {
                "witness_id": "eebo_agrippa_1651_a26565",
                "locator": "Book II, Ch. XLVI (Mansion 19)",
                "diff_note": "Agrippa 1651 译为铜印刻掩面女像与液态苏合香；Picatrix 原典载材质为 henc（一种铜合金）并记宿神 Annucel。",
            }
        ],
    },
    20: {
        "manuscript_folio": "MS BJ 793 (K) — Picatrix Liber I Cap. IV (§ 21) & Liber IV Cap. IX (§ 48)",
        "talismanic_image": {
            "latin_excerpt": (
                "Vicesima mansio est Alnaym, et est ad venandum in terra. "
                "Cum autem Luna fuerit in eadem mansione, facias in tabula stanni figuram caput et manus hominis, "
                "corpus equi cum quatuor pedibus et caudam habentis et in manibus arcum tenentis. "
                "Quam cum capillis vulpinis suffumigabis, et dicas: Tu, Queyhuc, fac me habere omnem terre venacionem, "
                "et quod statim veniant ad me."
            ),
            "iconography_summary": "锡片上刻人首人手马身四足带尾、手持弓箭之半人马射手像",
            "material_medium": "tin tablet (tabula stanni)",
            "wax_or_ink_color": "tin",
            "excerpt_witness_id": "ms_krakow_bj793_picatrix",
            "excerpt_language": "la",
        },
        "suffumigation": {
            "ingredients": ["fox_hair"],
            "latin_terms": ["capilli vulpini"],
            "ritual_note": "以狐毛熏制并随身携带，祈请宿神 Queyhuc 主陆地狩猎丰获",
        },
        "correspondences": {
            "incense_aromatics": ["fox_hair"],
            "ring_or_seal_metal": "tin",
            "associated_entities": ["Queyhuc"],
        },
        "variants": [
            {
                "witness_id": "eebo_agrippa_1651_a26565",
                "locator": "Book II, Ch. XLVI (Mansion 20)",
                "diff_note": "Agrippa 1651 写作狐头熏香（head of a Fox）；Picatrix IV ix 48 原典写作狐毛（capillis vulpinis）及宿神名 Queyhuc。",
            }
        ],
    },
    21: {
        "manuscript_folio": "MS BJ 793 (K) — Picatrix Liber I Cap. IV (§ 22) & Liber IV Cap. IX (§ 49)",
        "talismanic_image": {
            "latin_excerpt": (
                "Vicesima prima mansio est Albelda, et est ad destruendum. "
                "Cum autem Luna hanc perambulaverit mansionem, facias ymaginem hominis duas facies habentis, "
                "scilicet unam ex parte anteriori et aliam ex parte posteriori. "
                "Quam cum sulfure et carabe suffumigabis, et dicas: Tu, Bectue, evacua locum talis, et destrue eum. "
                "Ponas enim hanc ymaginem in bussula eris, et cum ea ponas sulfur et carabe et eciam capillos, "
                "et subterra eam in loco quem volueris."
            ),
            "iconography_summary": "前后双面男子像，置于铜盒内配硫磺、琥珀与毛发埋藏",
            "material_medium": "two-faced figure placed in a brass/copper box (bussula eris)",
            "wax_or_ink_color": "bronze",
            "excerpt_witness_id": "ms_krakow_bj793_picatrix",
            "excerpt_language": "la",
        },
        "suffumigation": {
            "ingredients": ["sulfur", "amber_carabe", "hair"],
            "latin_terms": ["sulfur", "carabe", "capilli"],
            "ritual_note": "以硫磺与琥珀（carabe）熏制，装入铜盒同毛发埋于目标处，祈请宿神 Bectue 毁坏荒废其地",
        },
        "correspondences": {
            "incense_aromatics": ["sulfur", "amber_carabe"],
            "ring_or_seal_metal": "copper_box",
            "associated_entities": ["Bectue"],
        },
        "variants": [
            {
                "witness_id": "eebo_agrippa_1651_a26565",
                "locator": "Book II, Ch. XLVI (Mansion 21)",
                "diff_note": "Agrippa 1651 将 carabe 译为 jet（黑玉）并称装入铜盒；Picatrix 原典用拉丁词 carabe（琥珀）并载宿神名 Bectue。",
            }
        ],
    },
    22: {
        "manuscript_folio": "MS BJ 793 (K) — Picatrix Liber I Cap. IV (§ 23) [NB: Liber IV Cap. IX § 50 抄本空缺 lacuna]",
        "talismanic_image": {
            "latin_excerpt": (
                "Vicesima secunda mansio dicitur Caadaldeba. Et incipit in primo gradu Capricorni, "
                "et durat usque ad gradum 12 minutum 51 secundum 26 eiusdem. "
                "In ista mansione facias ymagines ad infirmitates sanandas, inter duos homines discordiam ponendum, "
                "servos et captivos fugiendum, inter socios benevolenciam habendum et captivos evadendum. "
                "[Liber IV Cap. IX § 50 in codicibus Latinis lacunosus: 'Vicesima secunda mansio est . . . .']"
            ),
            "iconography_summary": "拉丁抄本 Liber IV Cap. IX § 50 处原典残缺（lacuna）；Liber I Cap. IV § 23 确载本宿护符主疗疾、解囚脱逃与同伴和睦",
            "material_medium": "unspecified in Latin Picatrix (IV ix 50 lacuna; see Agrippa variant)",
            "wax_or_ink_color": "unspecified",
            "excerpt_witness_id": "ms_krakow_bj793_picatrix",
            "excerpt_language": "la",
        },
        "suffumigation": {
            "ingredients": ["unspecified_lacuna_iv_ix_50"],
            "latin_terms": ["(lacuna in IV ix 50)"],
            "ritual_note": "拉丁本 Picatrix IV ix 50 抄本残缺未载具体图像与熏香，仅据 I iv 23 确载疗疾与脱逃之用（Agrippa 1651 II.46 补载铁印翼足兜鍪人像与水银熏香，记于 variants）",
        },
        "correspondences": {
            "incense_aromatics": [],
            "ring_or_seal_metal": "unspecified_lacuna",
            "associated_entities": ["(lacuna in IV ix 50)"],
        },
        "variants": [
            {
                "witness_id": "eebo_agrippa_1651_a26565",
                "locator": "Book II, Ch. XLVI (Mansion 22)",
                "diff_note": "因拉丁本 Picatrix IV ix 50 抄本空缺，Agrippa 1651 II.46 另据旁支补入铁印刻翼足戴盔男子像并以水银（Quicksilver）熏制，主战阵逃脱与防盗。",
            }
        ],
    },
    23: {
        "manuscript_folio": "MS BJ 793 (K) — Picatrix Liber I Cap. IV (§ 24) & Liber IV Cap. IX (§ 51)",
        "talismanic_image": {
            "latin_excerpt": (
                "Vicesima tercia mansio est Zaadebola, et est ad destruendum et devastandum. "
                "Cum autem Luna permanserit in illa mansione, facias sigillum ferreum, "
                "in quo facias ymaginem gatti caput canis habentis. Et ipsam cum capillis canis suffumigabis, "
                "et dicas: Tu, Zequebin, talem et talem locum evacua, et eum destrue et devasta. "
                "Cum autem hec mansio fuerit in ascendente, hoc sigillum ostendas stellis; "
                "et in sequenti nocte dictum sigillum subterra in loco quem destruere volueris."
            ),
            "iconography_summary": "铁印上刻犬首猫身像，宿升东方时向星展示，次夜埋于目标地",
            "material_medium": "iron seal (sigillum ferreum)",
            "wax_or_ink_color": "iron",
            "excerpt_witness_id": "ms_krakow_bj793_picatrix",
            "excerpt_language": "la",
        },
        "suffumigation": {
            "ingredients": ["dog_hair"],
            "latin_terms": ["capilli canis"],
            "ritual_note": "以犬毛熏制并在本宿升起时向星展示、次夜埋藏，祈请宿神 Zequebin 毁坏荒废目标地",
        },
        "correspondences": {
            "incense_aromatics": ["dog_hair"],
            "ring_or_seal_metal": "iron",
            "associated_entities": ["Zequebin"],
        },
        "variants": [
            {
                "witness_id": "eebo_agrippa_1651_a26565",
                "locator": "Book II, Ch. XLVI (Mansion 23)",
                "diff_note": "Agrippa 1651 亦载铁印犬首猫像与犬毛熏香，Picatrix 原典增载本宿居上升点时向星展示、次夜埋藏及宿神名 Zequebin。",
            }
        ],
    },
    24: {
        "manuscript_folio": "MS BJ 793 (K) — Picatrix Liber I Cap. IV (§ 25) & Liber IV Cap. IX (§ 52)",
        "talismanic_image": {
            "latin_excerpt": (
                "Vicesima quarta mansio est Caadazod, et est ad augmentandum armenta. "
                "Cum vero Luna fuerit in eadem, recipe cornu arietis castrati, quod bene munda et apta optime; "
                "et in ipso facias figuram mulieris in suis brachiis filium in similitudine lactantis tenentis. "
                "Et ipsam suffumigabis cum illa mundatura quam accepisti a dicto cornu, "
                "et dicas: Tu, Abrine, emenda et dirige armentum talis. "
                "Postea apta dictam ymaginem super collum unius arietis ipsius armenti."
            ),
            "iconography_summary": "阉公羊角（或牛角）上镌刻妇人怀抱婴儿哺乳像，系于羊群头羊或公牛颈部",
            "material_medium": "wether's horn or ox horn (cornu arietis castrati / cornu bovinum)",
            "wax_or_ink_color": "horn",
            "excerpt_witness_id": "ms_krakow_bj793_picatrix",
            "excerpt_language": "la",
        },
        "suffumigation": {
            "ingredients": ["ram_horn_shavings"],
            "latin_terms": ["mundatura cornu arietis"],
            "ritual_note": "以刮削羊角所得角屑熏制并系于头羊（或牛群公牛）颈部，祈请宿神 Abrine 繁盛畜群、免除瘟疫",
        },
        "correspondences": {
            "incense_aromatics": ["ram_horn_shavings"],
            "ring_or_seal_metal": "ram_horn",
            "associated_entities": ["Abrine"],
        },
        "variants": [
            {
                "witness_id": "eebo_agrippa_1651_a26565",
                "locator": "Book II, Ch. XLVI (Mansion 24)",
                "diff_note": "Agrippa 1651 简述公羊角刻哺乳妇人像并系于羊群；Picatrix 原典详载角屑熏香、牛群改用牛角系公牛颈及宿神 Abrine。",
            }
        ],
    },
    25: {
        "manuscript_folio": "MS BJ 793 (K) — Picatrix Liber I Cap. IV (§ 26) & Liber IV Cap. IX (§ 53)",
        "talismanic_image": {
            "latin_excerpt": (
                "Vicesima quinta mansio est Zaadalahbia, et est ad custodiendum arbores et messes a malis occasionibus. "
                "Cum autem Luna fuerit in eadem, facias sigillum ex ligno fici, "
                "in quo facias figuram hominis in similitudine arbores plantantis. "
                "Et cum floribus arborum suffumigabis ipsum, et dicas: "
                "Tu, Aziel, custodias messes meas atque meas arbores ut aliquod damnum aut aliquam malam occasionem non habeant. "
                "Et collocabis dictam ymaginem in una arbore in loco quem volueris custodiri."
            ),
            "iconography_summary": "无花果木印上刻植树男子像，悬挂于需守护之林木上",
            "material_medium": "fig-tree wood seal (lignum fici)",
            "wax_or_ink_color": "wood",
            "excerpt_witness_id": "ms_krakow_bj793_picatrix",
            "excerpt_language": "la",
        },
        "suffumigation": {
            "ingredients": ["tree_blossoms"],
            "latin_terms": ["flores arborum"],
            "ritual_note": "以林木花朵熏制并悬于果树，祈请宿神 Aziel 护佑庄稼与果木免遭灾损",
        },
        "correspondences": {
            "incense_aromatics": ["tree_blossoms"],
            "ring_or_seal_metal": "fig_wood",
            "associated_entities": ["Aziel"],
        },
        "variants": [
            {
                "witness_id": "eebo_agrippa_1651_a26565",
                "locator": "Book II, Ch. XLVI (Mansion 25)",
                "diff_note": "Agrippa 1651 与 Picatrix 一致载无花果木刻植树人像与无花果/树花熏香，原典明载宿神名 Aziel。",
            }
        ],
    },
    26: {
        "manuscript_folio": "MS BJ 793 (K) — Picatrix Liber I Cap. IV (§ 27) & Liber IV Cap. IX (§ 54)",
        "talismanic_image": {
            "latin_excerpt": (
                "Vicesima sexta mansio est Alfarg primus, et est ad generandum amorem. "
                "Cum autem Luna permanserit in eadem, recipe ceram albam et masticem, quas liquefacias insimul; "
                "ex quibus facias ymaginem mulieris capillos dissolutos habentis, "
                "ante se unum vas in similitudine ac si vellet suos capillos aptare tenentis. "
                "Et ex rebus redolentibus suffumigabis eam, et dicas: Tu, Tagriel, trahe me ad amorem et amiciciam talis mulieris. "
                "Ponas enim hanc ymaginem in bussula, et cum ea ponas ex rebus optime redolentibus, et eam tecum deferas."
            ),
            "iconography_summary": "白蜡与乳香脂熔合塑成披发梳妆女子像，面前置器皿，盛于香盒随身携带",
            "material_medium": "white wax and mastic figure in a scented box (bussula)",
            "wax_or_ink_color": "white",
            "excerpt_witness_id": "ms_krakow_bj793_picatrix",
            "excerpt_language": "la",
        },
        "suffumigation": {
            "ingredients": ["fragrant_aromatics"],
            "latin_terms": ["res optime redolentes"],
            "ritual_note": "以极芳香物熏制并同置小盒随身携带，祈请宿神 Tagriel 催生爱慕与亲善",
        },
        "correspondences": {
            "incense_aromatics": ["fragrant_aromatics"],
            "ring_or_seal_metal": "white_wax_and_mastic",
            "associated_entities": ["Tagriel"],
        },
        "variants": [
            {
                "witness_id": "eebo_agrippa_1651_a26565",
                "locator": "Book II, Ch. XLVI (Mansion 26)",
                "diff_note": "Agrippa 1651 载白蜡乳香脂塑洗梳发女子像并熏以芳物；Picatrix 原典增载盛于香盒（bussula）随身携带及宿神名 Tagriel。",
            }
        ],
    },
    27: {
        "manuscript_folio": "MS BJ 793 (K) — Picatrix Liber I Cap. IV (§ 28) & Liber IV Cap. IX (§ 55)",
        "talismanic_image": {
            "latin_excerpt": (
                "Vicesima septima mansio est Alfarg posterior, et est ad damnificandum balneum. "
                "Cum autem Luna fuerit in eadem, accipe terram rubeam, ex qua ymaginem hominis habentis alas facias, "
                "vas vacuum et perforatum in manibus tenentis ipsumque ad suum os elevando. "
                "Postea ponas totum in ignem quousque sit coctum. "
                "Postmodum pone in dicto vase assam fetidam et storacem liquidam, et dicas: "
                "Tu, Abliemel, damnifica tale balneum talis hominis. Et in eodem balneo dictam ymaginem sepelies."
            ),
            "iconography_summary": "红陶烧制有翼男子像，双手举起穿孔空瓶凑近口边，瓶内置阿魏与液态苏合香",
            "material_medium": "fired red clay figure (terra rubea cocta)",
            "wax_or_ink_color": "red_clay",
            "excerpt_witness_id": "ms_krakow_bj793_picatrix",
            "excerpt_language": "la",
        },
        "suffumigation": {
            "ingredients": ["asafoetida", "liquid_storax"],
            "latin_terms": ["assa fetida", "storax liquida"],
            "ritual_note": "将阿魏与液态苏合香置入陶像所举穿孔瓶内并埋于浴池，祈请宿神 Abliemel 败坏水源/浴场",
        },
        "correspondences": {
            "incense_aromatics": ["asafoetida", "liquid_storax"],
            "ring_or_seal_metal": "red_clay",
            "associated_entities": ["Abliemel"],
        },
        "variants": [
            {
                "witness_id": "eebo_agrippa_1651_a26565",
                "locator": "Book II, Ch. XLVI (Mansion 27)",
                "diff_note": "Agrippa 1651 载红泥有翼人持穿孔空器并置阿魏与液态苏合香以毁泉池；Picatrix 原典具体言毁坏浴池（balneum）及宿神 Abliemel。",
            }
        ],
    },
    28: {
        "manuscript_folio": "MS BJ 793 (K) — Picatrix Liber I Cap. IV (§ 29) & Liber IV Cap. IX (§ 56)",
        "talismanic_image": {
            "latin_excerpt": (
                "Vicesima octava mansio est Arrexe, et est ad congregandum pisces ad locum unum. "
                "Quando vero Luna fuerit in hac mansione, facias de henc (que est una maneries eris) sigillum, "
                "in quo sculpes ymaginem piscis spinam coloratam habentis; in cuius vero latere nomen domini istius mansionis scribas. "
                "Et cum corio piscis marini eum suffumigabis. Postmodum ipsum filo ligabis; "
                "et proice in aquam — videlicet, ad locum ad quem volueris pisces coadunari."
            ),
            "iconography_summary": "铜合金（henc）印章上刻彩色背脊之鱼像，鱼侧铭刻宿神名 Anuxi，系线投水聚鱼",
            "material_medium": "copper alloy seal (henc / una maneries eris)",
            "wax_or_ink_color": "copper",
            "excerpt_witness_id": "ms_krakow_bj793_picatrix",
            "excerpt_language": "la",
        },
        "suffumigation": {
            "ingredients": ["sea_fish_skin"],
            "latin_terms": ["corium piscis marini"],
            "ritual_note": "以海鱼皮熏制、系线投入欲聚鱼之水域，祈请宿神 Anuxi 召集鱼群",
        },
        "correspondences": {
            "incense_aromatics": ["sea_fish_skin"],
            "ring_or_seal_metal": "copper_henc",
            "associated_entities": ["Anuxi"],
        },
        "variants": [
            {
                "witness_id": "eebo_agrippa_1651_a26565",
                "locator": "Book II, Ch. XLVI (Mansion 28)",
                "diff_note": "Agrippa 1651 仅称铜制鱼像并熏以海鱼皮投水聚鱼；Picatrix 原典详载材质 henc、彩色鱼脊、鱼侧铭宿神名 Anuxi 及系线投水。",
            }
        ],
    },
}


def main() -> None:
    data = json.loads(ALL_28_PATH.read_text(encoding="utf-8"))
    by_idx = {int(item["mansion_index"]): item for item in data}
    for idx, patch in MANSIONS_6_28_LATIN.items():
        if idx not in by_idx:
            raise ValueError(f"Missing mansion_index {idx}")
        entry = by_idx[idx]
        for k, v in patch.items():
            entry[k] = v
    ordered = [by_idx[i] for i in range(1, 29)]
    ALL_28_PATH.write_text(json.dumps(ordered, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n")
    print(f"[PASS] 已更新第 6–28 宿一手拉丁抄本原文 -> {ALL_28_PATH} (总计 {len(ordered)} 宿)")


if __name__ == "__main__":
    main()
