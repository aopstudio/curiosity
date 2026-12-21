"""Controlled vocabularies: knowledge domains, entity types, event types."""

from __future__ import annotations

DOMAINS = [
    {
        "id": "history",
        "name": "历史",
        "name_en": "History",
        "description": "王朝更替、思想运动与塑造时代的事件",
        "color": "#96684F",
        "glyph": "hourglass",
    },
    {
        "id": "science",
        "name": "科学",
        "name_en": "Science",
        "description": "物理、化学与生命世界的规律",
        "color": "#4F7A7C",
        "glyph": "atom",
    },
    {
        "id": "astronomy",
        "name": "天文",
        "name_en": "Astronomy",
        "description": "从行星轨道到宇宙的结构",
        "color": "#5E6D96",
        "glyph": "orbit",
    },
    {
        "id": "mathematics",
        "name": "数学",
        "name_en": "Mathematics",
        "description": "形式、证明与数字的语言",
        "color": "#7C6A52",
        "glyph": "compass",
    },
    {
        "id": "technology",
        "name": "技术",
        "name_en": "Technology",
        "description": "工具、机器与人类的造物",
        "color": "#7F7350",
        "glyph": "gear",
    },
    {
        "id": "literature",
        "name": "文学",
        "name_en": "Literature",
        "description": "故事、诗歌与语言的艺术",
        "color": "#96595D",
        "glyph": "quill",
    },
    {
        "id": "art",
        "name": "艺术",
        "name_en": "Art",
        "description": "绘画、流派与审美经验",
        "color": "#A97643",
        "glyph": "palette",
    },
    {
        "id": "philosophy",
        "name": "哲学",
        "name_en": "Philosophy",
        "description": "关于存在、知识与善的追问",
        "color": "#64745C",
        "glyph": "laurel",
    },
    {
        "id": "architecture",
        "name": "建筑",
        "name_en": "Architecture",
        "description": "空间、结构与营造的技艺",
        "color": "#877B68",
        "glyph": "temple",
    },
    {
        "id": "music",
        "name": "音乐",
        "name_en": "Music",
        "description": "声音的组织方式与它的历史",
        "color": "#86628F",
        "glyph": "lyre",
    },
    {
        "id": "geography",
        "name": "地理",
        "name_en": "Geography",
        "description": "地貌、气候与地球系统",
        "color": "#4E7B65",
        "glyph": "globe",
    },
    {
        "id": "books",
        "name": "文献",
        "name_en": "Books & Bibliography",
        "description": "书籍、印刷、目录与知识的保存",
        "color": "#8A5F3C",
        "glyph": "book",
    },
]

DOMAIN_MAP = {d["id"]: d for d in DOMAINS}
DOMAIN_IDS = [d["id"] for d in DOMAINS]

ENTITY_TYPES = {
    "person": {"name": "人物", "shape": "ellipse"},
    "place": {"name": "地点", "shape": "diamond"},
    "concept": {"name": "概念", "shape": "round-rectangle"},
    "work": {"name": "作品", "shape": "triangle"},
    "event": {"name": "事件", "shape": "hexagon"},
    "organization": {"name": "机构", "shape": "pentagon"},
    "object": {"name": "器物", "shape": "rectangle"},
    "discipline": {"name": "学科", "shape": "octagon"},
}

RELATION_SOURCES = {
    "curated": "明确关系",
    "wikidata": "结构化关系",
    "semantic": "主题关联",
}

EVENT_TYPES = {
    "impression",
    "open",
    "read",
    "bookmark",
    "unbookmark",
    "like",
    "skip",
    "explore_related",
    "search",
}


def domain_info(domain_id: str) -> dict:
    return DOMAIN_MAP.get(
        domain_id,
        {
            "id": domain_id,
            "name": domain_id,
            "name_en": domain_id.title(),
            "description": "",
            "color": "#77766F",
            "glyph": "book",
        },
    )


# Editorial mapping, exact labels only. Unknown/ambiguous evidence stays unclassified.
# This is not a classifier trained on titles, or a statement from Wikipedia.
CATEGORY_LABELS = {
    "history": ["历史", "歷史", "中国历史", "中國歷史", "世界史", "历史学", "歷史學"],
    "science": ["科学", "科學", "自然科学", "自然科學", "生物学", "生物學", "物理学", "物理學", "化学", "化學"],
    "astronomy": ["天文学", "天文學", "行星", "恒星", "星系", "天體", "天体"],
    "mathematics": ["数学", "數學", "代数", "代數", "几何学", "幾何學", "数论", "數論"],
    "technology": ["技术", "技術", "计算机科学", "計算機科學", "编程语言", "編程語言", "程式語言", "程序设计语言", "程序設計語言", "软件", "軟體", "软件工程", "軟體工程", "人工智能"],
    "literature": ["文学", "文學", "小说", "小說", "诗歌", "詩歌", "中国文学", "中國文學"],
    "art": ["艺术", "藝術", "绘画", "繪畫", "雕塑", "美术", "美術"],
    "philosophy": ["哲学", "哲學", "逻辑学", "邏輯學", "伦理学", "倫理學"],
    "architecture": ["建筑", "建築", "建筑学", "建築學", "建筑物", "建築物"],
    "music": ["音乐", "音樂", "乐器", "樂器", "古典音乐", "古典音樂"],
    "geography": ["地理", "地理学", "地理學", "河流", "山脉", "山脈", "岛屿", "島嶼"],
    "books": ["书目", "書目", "文献学", "文獻學", "目录学", "目錄學", "史部目錄類", "史部目录类", "版本学", "版本學", "印刷术", "印刷術"],
}
CATEGORY_DOMAIN = {label: key for key, labels in CATEGORY_LABELS.items() for label in labels}
