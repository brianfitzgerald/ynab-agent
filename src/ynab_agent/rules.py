from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class CategoryRule:
    pattern: re.Pattern[str]
    category: str
    label: str

    @classmethod
    def from_text(cls, pattern: str, category: str, label: str) -> CategoryRule:
        return cls(re.compile(pattern, re.IGNORECASE), category, label)


RULES = [
    CategoryRule.from_text(r"YSI\*FIRSTKEY|FIRSTKEY HOMES", "Bills: 🏠 Rent", "rent"),
    CategoryRule.from_text(r"GOOGLE \*FIBER", "Bills: 💻 TV, phone and internet", "internet"),
    CategoryRule.from_text(
        r"MSI INSURANCE|PROGRESSIVE INS|INSURANCE",
        "Bills: 📄 Insurance",
        "insurance",
    ),
    CategoryRule.from_text(r"SPOTIFY|APPLE MUSIC", "Bills: 🎵 Music", "music"),
    CategoryRule.from_text(
        r"FUNIMATION|HBO|PARAMOUNT|YOUTUBE|NETFLIX|HULU|PEACOCK|DISNEY|CRUNCHYROLL|NEBULA",
        "Bills: 📺 TV streaming",
        "streaming",
    ),
    CategoryRule.from_text(r"CLUBPILATES|YMCA", "Bills: 💪 Fitness", "fitness"),
    CategoryRule.from_text(
        r"ANTHROPIC|OPENAI|MIDJOURNEY|CURSOR|CLAUDE|INTERCONNECTS\.AI|THINKING MACHINES",
        "Personal Development: AI Tools",
        "ai tools",
    ),
    CategoryRule.from_text(
        r"AMAZON WEB SERVICES|GOOGLE \*CLOUD|DATHOST|CLOUDFLARE",
        "Personal Development: Compute",
        "compute",
    ),
    CategoryRule.from_text(
        r"FIGMA|JETBRAINS|GITHUB|LEETCODE|MEDIUM|BLENDERMARKET|OBSIDIAN|APPLE\.COM/BILL|"
        r"EDUCATIVE|PADDLE\.NET|SQSP\* DOMAIN|FILE PILOT|TEBEX|WYZE|GOOGLE \*GOOGLE ONE|"
        r"1 MONTH MEMBER",
        "Bills: Tech Subscriptions",
        "tech subscriptions",
    ),
    CategoryRule.from_text(r"PY \*KANSAS CITY PEST", "Bills: ⚡️ Utilities", "utilities"),
    CategoryRule.from_text(
        r"PRICE CHOPPER|HY-VEE|TRADER JOE|ALDI|NATURAL GROCERS|FRANPRIX|"
        r"LE MARCHE DU|LS LA FRAIRIE|SASU POIRSSONNIERE",
        "Needs: 🛒 Groceries",
        "groceries",
    ),
    CategoryRule.from_text(
        r"QT |PHILLIPS 66|CASEY S|GO CAR WASH|AIR/TIRE|NAYAX EV|JAY WOLFE TOYOTA",
        "Needs: 🛞 Transportation",
        "transportation",
    ),
    CategoryRule.from_text(
        r"LOWES|WESTLAKE ACE|HOME DEPOT|MENARDS|LARRYS NURSERY|IKEA MERRIAM|"
        r"HOBBY-LOBBY|SP CRAFT CLUB",
        "Wants: 🛍️ Shopping",
        "shopping",
    ),
    CategoryRule.from_text(
        r"WAL-MART|WM SUPERCENTER|DOLLAR TREE|TARGET|DAISO|RALLY HOUSE|MICRO CENTER|"
        r"HAMMERPRESS|ALIPAYUSINC",
        "Wants: 🛍️ Shopping",
        "shopping",
    ),
    CategoryRule.from_text(r"AMAZON (MARK|RETA|PRIME)|AMZN", "Wants: Amazon Stuff", "amazon"),
    CategoryRule.from_text(
        r"DOORDASH|DD \*|TST\*|MCDONALD|CHICK-FIL|CHIPOTLE|COFFEE|"
        r"FIREHOUSE|CHAR BAR|STARBUCKS|PANERA|TACO|PIZZA|BURGER|DOMINO|CHICKEN N PICKLE|"
        r"JIMMY JOHNS|CHILI|CORNER CAFE|PANDA EXPRESS|PRETAMANGER|"
        r"COJEAN|GREEKIA|MCDO|MC DONALDS|ARBY|CITY MARKET @MCI|WALLSTREETST|"
        r"STELLIS NEWS|SELECTA|RELAY|DUTCH BROS|CAFE|MOXIE BY KC|MEETTIPPY|"
        r"SOLI DEO|CINDER BLOCK",
        "Wants: 🍽️ Dining out",
        "dining",
    ),
    CategoryRule.from_text(
        r"PETSMART|TAYLOR ANIMAL|CHEWY|SHAMPOOCHES",
        "Needs: 🐾 Pets",
        "pets",
    ),
    CategoryRule.from_text(
        r"NAIL|LASH|BROW|SKIN|HAIR|BARBER|SALON|ULTA|SPORT CLIPS|PHARMA|MEDICAL|"
        r"EYE SURGERY|MERITASHEALTH|WALGREENS",
        "Needs: 💆 Personal care",
        "personal care",
    ),
    CategoryRule.from_text(
        r"STEAM|FANDANGO|AUDIBLE|BANDCAMP|NYTIMES|NEWYORKER|PITCHFORK|WSJ|"
        r"PATREON|LIBRARY|SIGNAL FOUNDATION|ATLANTA BUSINESS CHRON|CNNST",
        "Wants: 🍿 Entertainment",
        "entertainment",
    ),
    CategoryRule.from_text(r"AMERICAN CIVIL LIBERTI", "Wants: Treats", "treats"),
    CategoryRule.from_text(r"KC LIQUOR", "Wants: Treats", "treats"),
    CategoryRule.from_text(r"MONTHLY INSTALLMENTS", "Needs: 💳 Annual credit card fees", "fees"),
    CategoryRule.from_text(r"WF\*PARKVILLEMODERN|ABBOTTEVENTSKC", "Wants: 💍 Wedding", "wedding"),
    CategoryRule.from_text(
        r"SERVICE NAVIGO|RATP|DELTA|PARKING PERMIT",
        "Wants: ✈️ Travel",
        "travel",
    ),
]


def suggest_category(transaction: Any) -> str | None:
    payee = str(getattr(transaction, "payee_name", "") or "")
    for rule in RULES:
        if rule.pattern.search(payee):
            return rule.category
    return None
